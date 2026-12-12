"""Dataset del modelo armado desde la base de avisos, con una fila por propiedad publicada.

    python -m entrenamiento.dataset                       # venta, ventana de 180 días
    python -m entrenamiento.dataset --ventana-dias 90 --salida data/processed/dataset-base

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
  lectura de la fuente o en un barrido completo (aviso viejo, nuevo solo para nosotros). `importacion`:
  entró por un archivo importado (Zonaprop, Clarín). La prueba hacia adelante usa solo `incremental`.
- **Ventana móvil** sobre la primera vista, para no mezclar mercados de momentos distintos.
- **Errores de carga.** Se marcan con reglas que no dependen del precio por m² del propio barrio, y
  salen del ajuste (`entrena=False`) pero no de la medición. «USD/m² en el 1 % más bajo del barrio»
  queda solo como marca para revisar: sacarlo del entrenamiento recortaría justo los avisos baratos
  que la alerta tiene que encontrar.
- **Antigüedad 0 en Zonaprop** se toma como no informada (el sitio la usa por defecto), salvo que la
  descripción diga «a estrenar»; la marca `edad_cero_no_informada` lo deja a la vista.
- **Contrato de datos** (`entrenamiento.contrato_datos`): si una regla dura falla, el dataset no se arma.
  Suma `pin_calidad`, `pin_precision_m` (deducida de los decimales publicados) y `pin_compartido`.

Son precios de publicación, no de cierre ni tasaciones. Solo avisos en USD.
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
from entrenamiento import contrato_datos, entidades
from entrenamiento.modelo import OSM_GROUPS, available, duplicate_groups, load_osm
from precio_entorno.descripcion import PRICE_FIELDS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / 'data/local/real.sqlite3'
DEFAULT_RAW = ROOT / 'data/raw'
DEFAULT_OUT = ROOT / 'data/processed/dataset-base'
# Las mismas capas de puntos de interés del modelo publicado (resultados.json de `ampliado`).
DEFAULT_POI = (ROOT / 'data/raw/osm-20261107', ROOT / 'data/processed/poi-badata')
VENTANA_DIAS = 180
SCHEDULED = re.compile(r'^inmobiliarias-(\d{8})-\d{4}$')
LOAD_ERROR_RULES = {
    'cubierta_menor_mitad_total': 'cubierta < 50 % de la total',
    'menos_12_m2_por_ambiente': 'menos de 12 m² cubiertos por ambiente',
    'precio_menor_25k': 'precio < USD 25.000',
    'superficie_2_5_comparables': 'cubierta > 2,5 veces la mediana de su barrio y ambientes',
}
REVIEW_ONLY_RULES = {'p01_barrio': 'USD/m² en el 1 % más bajo del barrio (solo revisar)'}

QUERY = f"""
    SELECT l.id, l.neighborhood, l.covered_area, l.rooms, l.status, l.status_at, l.last_seen,
           l.price AS price_actual, d.captured_at, d.currency, d.total_area_m2, d.latitude, d.longitude,
           d.location_accuracy_m, d.expenses, d.age_years, d.condition, d.garages,
           {', '.join('d.' + f for f in PRICE_FIELDS)},
           (SELECT p.price FROM listing_prices p WHERE p.listing_id = l.id
            ORDER BY p.seen_at, p.rowid LIMIT 1) AS price,
           (SELECT COUNT(*) FROM listing_prices p WHERE p.listing_id = l.id) - 1 AS cambios_de_precio
    FROM listings l JOIN listing_details d ON d.listing_id = l.id
    WHERE d.currency = 'USD'
"""


def read_store(path):
    """Lee la base en modo solo lectura: el dataset nunca modifica la base de avisos."""
    with closing(sqlite3.connect(f'file:{Path(path).as_posix()}?mode=ro', uri=True)) as db:
        return pd.read_sql_query(QUERY, db)


def read_capture(folder):
    """Carpeta de captura de venta → carpeta, si fue programada, barridos completos por sitio e IDs leídos."""
    avisos = folder / 'avisos.json'
    if not avisos.exists():
        return None
    sweeps = folder / 'vistos.json'
    complete = ({site: bool(v.get('barrido_completo')) for site, v in
                 json.loads(sweeps.read_text(encoding='utf-8')).items()} if sweeps.exists() else {})
    ids = [r.get('listing_id') or r.get('id') for r in json.loads(avisos.read_text(encoding='utf-8'))]
    return {'carpeta': folder.name[len('inmobiliarias-'):], 'programada': bool(SCHEDULED.match(folder.name)),
            'barridos': complete, 'id': ids}


def capture_origins(raw):
    """{id: origen} según la primera carpeta de captura de venta en la que aparece cada aviso.

    `incremental` si esa carpeta es una corrida programada posterior al primer día de la fuente y no
    fue un barrido completo; si no, `stock`.
    """
    captures = [c for c in map(read_capture, sorted(Path(raw).glob('inmobiliarias-2*'))) if c]
    if not captures:
        return {}
    rows = pd.DataFrame(captures).explode('id').dropna(subset=['id']).reset_index(drop=True)
    rows['sitio'] = rows['id'].str.split(':', n=1).str[0]
    rows['dia'] = rows['carpeta'].str[:8]
    first_day = rows.groupby('sitio')['dia'].transform('min')
    swept = np.array([b.get(site, False) for b, site in zip(rows['barridos'], rows['sitio'])], dtype=bool)
    scheduled = rows['programada'].astype(bool) & (rows['dia'] > first_day) & ~swept
    rows['origen'] = np.where(scheduled, 'incremental', 'stock')
    first = rows.drop_duplicates('id', keep='first')  # las carpetas van en orden cronológico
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


def load_error_flags(df):
    """Una columna booleana por regla de error de carga, más `error_de_carga` y `revisar_p01`."""
    flags = pd.DataFrame(index=df.index)
    flags['cubierta_menor_mitad_total'] = df['covered_area'].div(df['total_area_m2']).lt(0.5)
    flags['menos_12_m2_por_ambiente'] = df['covered_area'].div(df['rooms'].where(df['rooms'] > 0)).lt(12)
    flags['precio_menor_25k'] = df['price'].lt(25_000)
    area_ref = df.groupby(['neighborhood', 'rooms'])['covered_area'].transform('median')
    flags['superficie_2_5_comparables'] = df['covered_area'].gt(2.5 * area_ref)
    flags['error_de_carga'] = flags[list(LOAD_ERROR_RULES)].any(axis=1)
    p01 = df.groupby('neighborhood')['precio_m2'].transform(lambda s: s.quantile(0.01))
    flags['revisar_p01'] = df['precio_m2'].lt(p01)
    return flags


def build(store_rows, origins, points, window_days=VENTANA_DIAS, shapes=None, matcher=None):
    """Del volcado de la base al dataset del modelo, con las columnas que espera `comparar_modelos.load_dataset`."""
    pins, contract = contrato_datos.check(store_rows, 'venta', shapes)
    contrato_datos.validate(contract)
    df = pd.concat([store_rows, pins], axis=1)
    df['captured_at'] = pd.to_datetime(df['captured_at'], format='ISO8601', utc=True).dt.tz_convert(None)
    end = df['captured_at'].max()
    start = end - pd.Timedelta(days=window_days)
    outside = int((df['captured_at'] < start).sum())
    df = df[df['captured_at'] >= start].reset_index(drop=True)
    for col in ('price', 'covered_area', 'rooms', 'total_area_m2', 'latitude', 'longitude',
                'location_accuracy_m', 'age_years', 'garages', *PRICE_FIELDS):
        df[col] = pd.to_numeric(df[col], errors='coerce') if col in df else np.nan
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
    flags = load_error_flags(df)
    df = pd.concat([df, flags], axis=1)
    df['entrena'] = ~df['error_de_carga']
    summary = {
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
        'pin_impreciso_por_fuente': df[df['pin_precision_m'].gt(contrato_datos.PIN_PRECISO_M)]['agency']
                                     .value_counts().to_dict(),
    }
    return df, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--base', type=Path, default=DEFAULT_DB)
    parser.add_argument('--capturas', type=Path, default=DEFAULT_RAW)
    parser.add_argument('--poi', type=Path, nargs='+', default=list(DEFAULT_POI))
    parser.add_argument('--ventana-dias', type=int, default=VENTANA_DIAS)
    parser.add_argument('--barrios', type=Path, default=contrato_datos.DEFAULT_BARRIOS)
    parser.add_argument('--salida', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if not args.base.exists():
        parser.exit(1, f'Error: no existe la base {args.base}\n')
    df, summary = build(read_store(args.base), capture_origins(args.capturas), load_osm(*args.poi),
                        args.ventana_dias, contrato_datos.shapes_by_barrio(args.barrios),
                        joblib.load(entidades.MATCHER) if entidades.MATCHER.exists() else None)
    args.salida.mkdir(parents=True, exist_ok=True)
    path = args.salida / 'dataset_modelo.csv'
    df.to_csv(path, index=False)
    summary.update({'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    'base': args.base.name, 'puntos_de_interes': [p.name for p in args.poi],
                    'dataset_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                    'nota': 'Precios de publicación (primera vista), no de cierre. Solo USD.'})
    (args.salida / 'manifiesto.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                                 encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
