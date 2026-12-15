"""Dataset del modelo armado desde la base de avisos, con una fila por propiedad publicada.

    python -m entrenamiento.dataset                       # venta, ventana de 180 días
    python -m entrenamiento.dataset --ventana-dias 90 --salida data/processed/dataset-base
    python -m entrenamiento.dataset --operacion alquiler  # alquiler en ARS/m² por mes → dataset-alquiler

Reglas, y por qué:
- **Una fila por aviso** (`id`), aunque se haya visto en muchas capturas: un aviso repetido no pesa más.
  Las copias del mismo inmueble comparten `grupo` para que no queden a ambos lados de una partición:
  `inmueble_id` del emparejador (`entrenamiento.entidades`) si ya se ajustó con etiquetas; si no, la regla
  anterior (`modelo.duplicate_groups`). El manifiesto dice cuál se usó. Además, las unidades de un mismo
  edificio (pines exactos a menos de 10 m) van al mismo `grupo`: un emprendimiento publica muchas unidades a
  la vez, con errores correlacionados, y si quedaran a ambos lados la CV sería optimista.
- **Precio de la primera vista** (`listing_prices`, el más antiguo). La alerta mira avisos nuevos; un
  aviso que sigue publicado semanas suele estar caro, y su precio actual metería sesgo de supervivencia.
- **Origen de la captura.** `incremental`: el aviso apareció por primera vez en una corrida programada que
  lee los más recientes de su fuente, así que es nuevo en el mercado. `stock`: apareció en la primera
  lectura de la fuente, en un barrido completo o en una lectura amplia (un sitio que aportó más avisos que una
  corrida de recientes, como Mob en un barrido, que nunca puede probarse completo), o la base ya lo había visto
  antes por otra vía (la carga inicial de Mob está en `mob-alquiler-20261108/`). Son avisos viejos, nuevos solo
  para nosotros. Zonaprop sigue la misma regla con sus carpetas (`zonaprop-<operación>-AAAAMMDD…`): una lectura
  de los más nuevos de cada barrio es como una corrida programada, y una de barrios completos, como un barrido
  (`read_zonaprop_capture`). `importacion`: entró por un archivo importado que no es una captura (Clarín). La
  prueba hacia adelante usa solo `incremental`.
- **Ventana móvil** sobre la primera vista, para no mezclar mercados de momentos distintos.
- **Errores de carga.** Se marcan con reglas que no dependen del precio por m² del propio barrio, y
  salen del ajuste (`entrena=False`) pero no de la medición. «USD/m² en el 1 % más bajo del barrio»
  queda solo como marca para revisar: sacarlo del entrenamiento recortaría justo los avisos baratos
  que la alerta tiene que encontrar.
- **Antigüedad 0 en Zonaprop** se toma como no informada (el sitio la usa por defecto), salvo que la
  descripción diga «a estrenar»; la marca `edad_cero_no_informada` lo deja a la vista.
- **Contrato de datos** (`entrenamiento.contrato_datos`): si una regla dura falla, el dataset no se arma.
  Suma `pin_calidad`, `pin_precision_m` (deducida de los decimales publicados) y `pin_compartido`.

**Alquiler.** Se toman las dos monedas. Los avisos en USD se llevan a pesos con el tipo de cambio oficial del BCRA
del día de su primera vista (`entrenamiento.cotizaciones`): el objetivo es ARS/m² por mes, y `moneda`
(la de publicación) queda como variable, porque los alquileres en dólares son otro segmento (más caros
por m² aun convertidos). `precio_publicado` y `cotizacion` conservan el original. No hay etiquetas de
duplicados de alquiler, así que los grupos salen de la regla anterior y de los edificios, no del emparejador.

Son precios de publicación, no de cierre ni tasaciones. En venta, solo avisos en USD.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import joblib
import pandas as pd

from actores.analytics.src.entorno import with_poi
from actores.analytics.src.entrada import LOAD_ERROR_RULES, load_error_flags as shared_load_error_flags
from entrenamiento import contrato_datos, entidades
from entrenamiento.modelo import OSM_GROUPS, available, duplicate_groups, load_osm
from precio_entorno.descripcion import PRICE_FIELDS, RENT_MODEL_FIELDS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / 'data/local/real.sqlite3'
DEFAULT_RAW = ROOT / 'data/raw'
DEFAULT_OUT = ROOT / 'data/processed/dataset-base'
# Las mismas capas de puntos de interés del modelo publicado (resultados.json de `ampliado`).
DEFAULT_POI = (ROOT / 'data/raw/osm-20261107', ROOT / 'data/processed/poi-badata')
VENTANA_DIAS = 180
RECENT_MAX = 200  # --max-avisos por defecto de precio_entorno.actualizar: una corrida de recientes no trae más
LEGACY_RECENT = 50  # Zonaprop antes del 13/12: lecturas de los 25 o 50 más nuevos por barrio
# Por operación: base, salida, prefijo de las carpetas de captura, moneda del objetivo y precio mínimo plausible.
OPERACIONES = {
    'venta': {'base': DEFAULT_DB, 'salida': DEFAULT_OUT, 'capturas': 'inmobiliarias-', 'zonaprop': 'zonaprop-venta-',
              'moneda': 'USD', 'precio_minimo': 25_000},
    'alquiler': {'base': ROOT / 'data/local/real-alquiler.sqlite3', 'salida': ROOT / 'data/processed/dataset-alquiler',
                 'capturas': 'inmobiliarias-alquiler-', 'zonaprop': 'zonaprop-alquiler-', 'moneda': 'ARS',
                 'precio_minimo': 100_000},
}
REVIEW_ONLY_RULES = {'p01_barrio': 'precio por m² en el 1 % más bajo del barrio (solo revisar)'}

QUERY = f"""
    SELECT l.id, l.neighborhood, l.covered_area, l.rooms, l.status, l.status_at, l.last_seen,
           l.price AS price_actual, d.captured_at, d.currency, d.total_area_m2, d.latitude, d.longitude,
           d.location_accuracy_m, d.expenses, d.age_years, d.condition, d.garages,
           {', '.join('d.' + f for f in PRICE_FIELDS)},
           (SELECT p.price FROM listing_prices p WHERE p.listing_id = l.id
            ORDER BY p.seen_at, p.rowid LIMIT 1) AS price,
           (SELECT COUNT(*) FROM listing_prices p WHERE p.listing_id = l.id) - 1 AS cambios_de_precio,
           (SELECT p.currency FROM listing_prices p WHERE p.listing_id = l.id
            ORDER BY p.seen_at, p.rowid LIMIT 1) AS moneda_primera,
           (SELECT MIN(p.seen_at) FROM listing_prices p WHERE p.listing_id = l.id) AS primera_vista
    FROM listings l JOIN listing_details d ON d.listing_id = l.id
"""


def read_store(path, operation='venta'):
    """Lee la base en modo solo lectura: el dataset nunca modifica la base de avisos. Venta: solo USD.

    El precio es el de la primera vista, y su moneda también: en alquiler, 13 avisos cambiaron de moneda después
    de publicarse. Así lo leen igual el dataset, el contrato de datos y su informe de calidad.
    """
    # Alquiler suma los rasgos que solo usa su modelo (amueblado, temporario); la base de venta puede no tenerlos.
    rent = ''.join(f', d.{f}' for f in RENT_MODEL_FIELDS) if operation == 'alquiler' else ''
    query = QUERY.replace(' AS primera_vista', ' AS primera_vista' + rent, 1)
    query += "    WHERE d.currency = 'USD'\n" if operation == 'venta' else ''
    with closing(sqlite3.connect(f'file:{Path(path).as_posix()}?mode=ro', uri=True)) as db:
        rows = pd.read_sql_query(query, db)
    return rows.assign(currency=rows['moneda_primera'].fillna(rows['currency']))


def read_capture(folder, prefix='inmobiliarias-'):
    """Carpeta de captura → carpeta, si fue programada, sitios leídos de punta a punta e IDs leídos.

    Un sitio se leyó de punta a punta si su barrido fue completo o si aportó más IDs que una corrida de
    recientes (`max_avisos` del registro; las carpetas viejas no lo guardan y valen las 200 por defecto).
    """
    avisos = folder / 'avisos.json'
    if not avisos.exists():
        return None
    sweeps, log = folder / 'vistos.json', folder / 'registro.json'
    seen = json.loads(sweeps.read_text(encoding='utf-8')) if sweeps.exists() else {}
    recent_max = (json.loads(log.read_text(encoding='utf-8')).get('max_avisos') if log.exists() else None) or RECENT_MAX
    wide = {site: bool(v.get('barrido_completo')) or len(v.get('ids') or ()) > recent_max for site, v in seen.items()}
    ids = [r.get('listing_id') or r.get('id') for r in json.loads(avisos.read_text(encoding='utf-8'))]
    scheduled = re.fullmatch(re.escape(prefix) + r'\d{8}-\d{4}', folder.name)
    return {'carpeta': folder.name[len(prefix):], 'programada': bool(scheduled),
            'barridos': wide, 'id': ids}


def read_zonaprop_capture(folder, prefix):
    """Carpeta de `precio_entorno.zonaprop_apify` → el mismo formato que `read_capture`.

    Una lectura de recientes (los N más nuevos de cada barrio) cuenta como programada; una lectura de todos los
    avisos del barrio, como barrido. El registro guarda `max_avisos` desde el 14/12/2026 (0: todos). Antes no lo
    guardaba: hasta el 07/12 todas las corridas leían los 25 o 50 más nuevos, y las del 13/12 (que ya registran
    `con_ficha`) leyeron barrios completos. Las relecturas (`--releer`) no tienen `captura` y no cuentan.
    """
    avisos, log_path = folder / 'avisos.json', folder / 'registro.json'
    if not (avisos.exists() and log_path.exists()):
        return None
    log = json.loads(log_path.read_text(encoding='utf-8'))
    if 'captura' not in log:
        return None
    received = max((run.get('recibidos') or 0 for run in log.get('corridas') or ()), default=0)
    limit = log.get('max_avisos')
    recent = (0 < limit <= RECENT_MAX) if limit is not None else ('con_ficha' not in log and received <= LEGACY_RECENT)
    ids = [r.get('listing_id') or r.get('id') for r in json.loads(avisos.read_text(encoding='utf-8'))]
    return {'carpeta': folder.name[len(prefix):], 'programada': recent, 'barridos': {'zonaprop': not recent},
            'id': ids}


def capture_origins(raw, prefix='inmobiliarias-', first_seen=None, reader=read_capture):
    """{id: origen} según la primera carpeta de captura de la operación en la que aparece cada aviso.

    `incremental` si esa carpeta es una corrida programada posterior al primer día de la fuente, el sitio
    no se leyó de punta a punta en ella y la base no había visto el aviso antes (`first_seen`: {id:
    primera vista ISO}, de `read_store`); si no, `stock`. `reader` lee cada carpeta (`read_zonaprop_capture`
    para las de Zonaprop).
    """
    folders = sorted(Path(raw).glob(f'{prefix}2*'))
    captures = [c for c in map(reader, folders, [prefix] * len(folders)) if c]
    if not captures:
        return {}
    rows = pd.DataFrame(captures).explode('id').dropna(subset=['id']).reset_index(drop=True)
    rows['sitio'] = rows['id'].str.split(':', n=1).str[0]
    rows['dia'] = rows['carpeta'].str[:8]
    first_day = rows.groupby('sitio')['dia'].transform('min')
    swept = np.array([b.get(site, False) for b, site in zip(rows['barridos'], rows['sitio'])], dtype=bool)
    scheduled = rows['programada'].astype(bool) & (rows['dia'] > first_day) & ~swept
    rows['origen'] = np.where(scheduled, 'incremental', 'stock')
    first = rows.drop_duplicates('id', keep='first').copy()  # las carpetas van en orden cronológico
    seen_day = first['id'].map(first_seen or {}).fillna('').astype(str).str[:10].str.replace('-', '')
    first.loc[seen_day.ne('') & seen_day.lt(first['dia']), 'origen'] = 'stock'
    return dict(zip(first['id'], first['origen']))


def poi_references(points):
    """Puntos de interés por variable de entorno, en el formato que guarda el artefacto del modelo.

    Un grupo con alguna categoría faltante o truncada queda afuera (sin dato), igual que `modelo.amenities`.
    """
    refs = {}
    for name, (kind, files) in OSM_GROUPS.items():
        found = available(points, files)
        if len(found) == len(files):
            refs[name] = (kind, np.vstack(found))
    return refs


def load_error_flags(df, min_price=25_000):
    """Las reglas de error de carga del servicio (`entrada.load_error_flags`), más `revisar_p01`."""
    flags = shared_load_error_flags(df, min_price=min_price)
    p01 = df.groupby('neighborhood')['precio_m2'].transform(lambda s: s.quantile(0.01))
    flags['revisar_p01'] = df['precio_m2'].lt(p01)
    return flags


def in_pesos(df, rates):
    """Alquiler: precio en ARS con la cotización oficial del día de la primera vista; conserva el publicado.

    `moneda` reemplaza a `currency`: el precio ya no está en la moneda publicada (ver `entrada.validate`).
    """
    from entrenamiento.cotizaciones import rate_on

    currency = df['currency']
    rate = np.where(currency.eq('USD'), rate_on(df['primera_vista'].fillna(df['captured_at']), rates), 1.0)
    return df.assign(moneda=currency, precio_publicado=df['price'], cotizacion=rate,
                     price=df['price'] * rate).drop(columns=['currency'])


def build(store_rows, origins, points, window_days=VENTANA_DIAS, shapes=None, matcher=None, operation='venta',
          rates=None):
    """Del volcado de la base al dataset del modelo, con las columnas que espera `comparar_modelos.load_dataset`.

    En alquiler, `rates` es la serie de `cotizaciones.load()` y el objetivo queda en ARS/m² por mes.
    """
    pins, contract = contrato_datos.check(store_rows, operation, shapes)
    contrato_datos.validate(contract)
    df = pd.concat([store_rows, pins], axis=1)
    df['captured_at'] = pd.to_datetime(df['captured_at'], format='ISO8601', utc=True).dt.tz_convert(None)
    end = df['captured_at'].max()
    start = end - pd.Timedelta(days=window_days)
    outside = int((df['captured_at'] < start).sum())
    df = df[df['captured_at'] >= start].reset_index(drop=True)
    for col in ('price', 'covered_area', 'rooms', 'total_area_m2', 'latitude', 'longitude',
                'location_accuracy_m', 'expenses', 'age_years', 'garages', *PRICE_FIELDS,
                *(RENT_MODEL_FIELDS if operation == 'alquiler' else ())):
        df[col] = pd.to_numeric(df[col], errors='coerce') if col in df else np.nan
    if operation == 'alquiler':
        df = in_pesos(df, rates)
        unconverted = df['price'].isna()
        df = df[~unconverted].reset_index(drop=True)
    df['precio_m2'] = df['price'] / df['covered_area']
    df['agency'] = df['id'].map(lambda i: i.split(':', 1)[0])
    # Pines aproximados, como el modelo publicado: sin precisión declarada, el punto del aviso se usa igual.
    df['pin_para_radio'] = df['latitude'].notna() & df['longitude'].notna()
    df['inmueble'] = entidades.group_ids(df, matcher) if matcher else duplicate_groups(df)
    df['edificio'] = entidades.building_ids(df)
    df['unidades_mismo_edificio'] = entidades.units_in_building(df, df['edificio'])
    df['grupo'] = entidades.partition_blocks(df['inmueble'], df['edificio'])
    df['origen_captura'] = df['id'].map(origins).fillna('importacion')
    zero = df['agency'].eq('zonaprop') & df['age_years'].eq(0) & ~df['new_build'].eq(1)
    df['edad_cero_no_informada'] = zero
    df.loc[zero, 'age_years'] = np.nan
    df = with_poi(df.assign(**dict.fromkeys(OSM_GROUPS, np.nan)), poi_references(points))
    flags = load_error_flags(df, OPERACIONES[operation]['precio_minimo'])
    df = pd.concat([df, flags], axis=1)
    df['entrena'] = ~df['error_de_carga']
    summary = {
        'operacion': operation, 'moneda_objetivo': OPERACIONES[operation]['moneda'],
        'ventana': {'dias': window_days, 'desde': str(start)[:10], 'hasta': str(end)[:10],
                    'fuera_de_ventana': outside},
        'avisos': len(df), 'grupos': int(df['grupo'].nunique()),
        'grupos_segun': 'emparejador' if matcher else 'regla anterior (modelo.duplicate_groups)',
        'inmuebles': int(df['inmueble'].nunique()),
        'edificios_con_varias_unidades': int(df['edificio'].duplicated(keep=False).groupby(df['edificio']).any().sum()),
        'avisos_en_edificios_con_varias_unidades': int(df['edificio'].duplicated(keep=False).sum()),
        'por_fuente': df['agency'].value_counts().to_dict(),
        'por_origen': df['origen_captura'].value_counts().to_dict(),
        'por_mes': df['captured_at'].dt.strftime('%Y-%m').value_counts().sort_index().to_dict(),
        'errores_de_carga': {
            'reglas': LOAD_ERROR_RULES, 'solo_revisar': REVIEW_ONLY_RULES,
            'por_regla': {k: int(flags[k].sum()) for k in [*LOAD_ERROR_RULES, 'revisar_p01']},
            'fuera_del_entrenamiento': int(flags['error_de_carga'].sum())},
        'edad_cero_zonaprop_como_faltante': int(zero.sum()),
        'con_cambios_de_precio': int(df['cambios_de_precio'].gt(0).sum()),
        'contrato': {'blandas': contract['blandas'], 'calidad_pin_verificada': contract['calidad_pin_verificada']},
        **({'por_moneda': df['moneda'].value_counts().to_dict(),
            'sin_cotizacion': int(unconverted.sum())} if operation == 'alquiler' else {}),
        'pin_impreciso_por_fuente': df[df['pin_precision_m'].gt(contrato_datos.PIN_PRECISO_M)]['agency']
                                     .value_counts().to_dict(),
    }
    return df, summary


def assemble(operation='venta', base=None, captures=DEFAULT_RAW, poi=DEFAULT_POI, window_days=VENTANA_DIAS,
             barrios=None, rates_path=None):
    """El dataset de una operación tal como lo usan el entrenamiento y el ciclo: la misma base, el mismo contrato
    de datos (formas de los barrios), el mismo emparejador de duplicados y, en alquiler, la misma serie del BCRA.

    Devuelve (frame, resumen). Un problema de entrada (falta la base o la serie) es un ValueError.
    """
    config = OPERACIONES[operation]
    base = Path(base or config['base'])
    if not base.exists():
        raise ValueError(f'No existe la base {base}.')
    rates = None
    if operation == 'alquiler':
        from entrenamiento import cotizaciones
        path = Path(rates_path or cotizaciones.DEFAULT_PATH)
        if not path.exists():
            raise ValueError(f'Falta la serie de cotizaciones {path}: corré `python -m entrenamiento.cotizaciones`.')
        rates, _ = cotizaciones.load(path)
    # El emparejador se ajustó con pares de venta: en alquiler no está validado y se usa la regla anterior.
    matcher = joblib.load(entidades.MATCHER) if operation == 'venta' and entidades.MATCHER.exists() else None
    shapes = contrato_datos.shapes_by_barrio(barrios or contrato_datos.DEFAULT_BARRIOS)
    store = read_store(base, operation)
    first_seen = dict(zip(store['id'], store['primera_vista']))
    origins = {**capture_origins(captures, config['capturas'], first_seen),
               **capture_origins(captures, config['zonaprop'], first_seen, read_zonaprop_capture)}
    df, summary = build(store, origins,
                        load_osm(*poi), window_days, shapes, matcher, operation, rates)
    summary.update(base=base.name, puntos_de_interes=[Path(p).name for p in poi])
    return df, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--operacion', choices=list(OPERACIONES), default='venta')
    parser.add_argument('--base', type=Path, help='por defecto, la base real de la operación')
    parser.add_argument('--capturas', type=Path, default=DEFAULT_RAW)
    parser.add_argument('--poi', type=Path, nargs='+', default=list(DEFAULT_POI))
    parser.add_argument('--ventana-dias', type=int, default=VENTANA_DIAS)
    parser.add_argument('--barrios', type=Path, default=contrato_datos.DEFAULT_BARRIOS)
    parser.add_argument('--cotizaciones', type=Path, help='serie del BCRA (alquiler; ver entrenamiento.cotizaciones)')
    parser.add_argument('--salida', type=Path, help='por defecto, la carpeta del dataset de la operación')
    args = parser.parse_args(argv)
    out = args.salida or OPERACIONES[args.operacion]['salida']
    try:
        df, summary = assemble(args.operacion, args.base, args.capturas, args.poi, args.ventana_dias, args.barrios,
                               args.cotizaciones)
    except ValueError as error:
        parser.exit(1, f'Error: {error}\n')
    out.mkdir(parents=True, exist_ok=True)
    path = out / 'dataset_modelo.csv'
    df.to_csv(path, index=False)
    nota = ('Precios de publicación (primera vista), no de cierre. Solo USD.' if args.operacion == 'venta' else
            'Alquiler mensual publicado (primera vista), en ARS con el oficial del BCRA del día; no de cierre.')
    summary.update({'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    'dataset_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'nota': nota})
    (out / 'manifiesto.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                         encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
