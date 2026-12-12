"""Contrato de datos del dataset del modelo: qué tiene que cumplir la base antes de entrenar, y qué conviene mirar.

    python -m entrenamiento.contrato_datos                     # venta, escribe reports/datos/calidad.{md,json}
    python -m entrenamiento.contrato_datos --operacion alquiler

Dos clases de reglas:
- **Duras.** Si alguna falla, el dataset no se arma: id repetido, moneda que no corresponde a la operación,
  precio, superficie o ambientes fuera de los rangos del importador (`precio_entorno.contrato`), fecha de
  captura ilegible o futura, coordenadas fuera de CABA. El importador ya filtra casi todo esto; el contrato
  comprueba que la base siga cumpliéndolo.
- **Blandas.** Se cuentan por fuente y quedan en el informe, pero no frenan nada: total menor que la cubierta,
  USD/m² fuera de rango, pin fuera de su barrio, pin impreciso o compartido por muchos avisos.

**Precisión del pin.** Ninguna fuente declara la precisión de sus coordenadas (`location_accuracy_m` está
vacío). Se deduce de los decimales publicados: con 3 decimales el punto puede estar a ~110 m del real, con 2
a ~1,1 km. Century 21 publica 1 a 3 decimales en dos de cada tres avisos, así que sus distancias al entorno
son poco más que el barrio. `pin_precision_m` lo vuelve una columna que usan el dataset, el modelo y la
resolución de duplicados.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from precio_entorno import contrato, ubicacion

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BARRIOS = ROOT / 'data/processed/entorno/barrios.geojson'
DEFAULT_OUT = ROOT / 'reports/datos'
METROS_POR_GRADO = 111_320
LAT_CABA = (-34.73, -34.52)
LON_CABA = (-58.54, -58.32)
PIN_PRECISO_M = 150      # hasta 3 decimales en ambas coordenadas, ~110 m
PIN_COMPARTIDO = 5       # el mismo punto exacto en 5 o más avisos: suele ser un pin genérico de la zona
FIELDS = ('total_area_m2', 'latitude', 'expenses', 'age_years', 'garages', 'floor')

HARD = {
    'id_repetido': 'el mismo id aparece más de una vez',
    'moneda_invalida': 'moneda que no corresponde a la operación',
    'precio_fuera_de_rango': 'precio fuera del rango del importador',
    'cubierta_fuera_de_rango': 'superficie cubierta fuera del rango del importador',
    'ambientes_fuera_de_rango': 'ambientes fuera del rango del importador',
    'captura_ilegible_o_futura': 'fecha de captura ilegible o posterior a hoy',
    'coordenadas_fuera_de_caba': 'coordenadas fuera del rectángulo de CABA',
}
SOFT = {
    'total_menor_cubierta': 'superficie total menor que la cubierta',
    'precio_m2_fuera_de_rango': 'USD/m² fuera del rango del importador (solo venta)',
    'pin_fuera_del_barrio': 'pin a más de 500 m de su barrio',
    'pin_impreciso': f'pin con precisión peor que {PIN_PRECISO_M} m (según sus decimales)',
    'pin_compartido': f'el mismo punto exacto en {PIN_COMPARTIDO} o más avisos',
}


def decimals(values):
    """Decimales significativos de cada coordenada (NaN si falta), leídos de su representación más corta."""
    text = pd.Series(values, dtype=float).map(lambda v: repr(v) if np.isfinite(v) else '')
    fraction = text.str.partition('.')[2].str.rstrip('0')
    return fraction.str.len().where(text.ne(''))


def pin_precision_m(lat, lon):
    """Precisión aproximada del pin en metros: un paso del último decimal publicado de la coordenada más corta."""
    places = pd.concat([decimals(lat), decimals(lon)], axis=1).min(axis=1, skipna=False)
    return METROS_POR_GRADO * np.power(10.0, -places)


def shapes_by_barrio(path):
    """{barrio oficial: geometría GeoJSON}, o {} si las capas del entorno no se generaron."""
    path = Path(path)
    if not path.exists():
        return {}
    features = json.loads(path.read_text(encoding='utf-8'))['features']
    return {f['properties'].get('barrio'): f['geometry'] for f in features}


def pin_quality(df, shapes):
    """`ubicacion.quality` de cada aviso contra su barrio: publicada, aproximada o None (sin pin o fuera)."""
    out = pd.Series(None, index=df.index, dtype=object)
    if not shapes:
        return out
    has_pin = df['latitude'].notna() & df['longitude'].notna()
    for barrio, rows in df[has_pin].groupby('neighborhood'):
        points = list(zip(rows['longitude'].astype(float), rows['latitude'].astype(float)))
        out.loc[rows.index] = ubicacion.qualities(points, shapes.get(barrio))
    return out


def pin_shared(df):
    """Cuántos avisos comparten exactamente el mismo punto (0 sin pin)."""
    key = df['latitude'].round(6).astype(str) + ',' + df['longitude'].round(6).astype(str)
    counts = key.map(key.value_counts())
    return counts.where(df['latitude'].notna() & df['longitude'].notna(), 0).astype(int)


def in_range(series, bounds):
    low, high = bounds
    return series.between(low, high)


def hard_flags(df, operation, today=None):
    """Una columna booleana por regla dura (True = falla)."""
    today = pd.Timestamp(today or datetime.now(timezone.utc)).tz_localize(None) + pd.Timedelta(days=1)
    currency = df['currency'].fillna('USD')
    allowed = set(contrato.CURRENCIES[operation].values())
    price_ok = pd.Series(False, index=df.index)
    for code in allowed:
        bounds = contrato.PRICE_RANGES.get((operation, code), contrato.PRICE_USD)
        price_ok |= currency.eq(code) & in_range(df['price'], bounds)
    captured = pd.to_datetime(df['captured_at'], format='ISO8601', utc=True, errors='coerce').dt.tz_convert(None)
    pin = df['latitude'].notna() & df['longitude'].notna()
    outside = pin & ~(in_range(df['latitude'], LAT_CABA) & in_range(df['longitude'], LON_CABA))
    return pd.DataFrame({
        'id_repetido': df['id'].duplicated(keep=False),
        'moneda_invalida': ~currency.isin(allowed),
        'precio_fuera_de_rango': ~price_ok,
        'cubierta_fuera_de_rango': ~in_range(df['covered_area'], contrato.COVERED_AREA_M2),
        'ambientes_fuera_de_rango': ~in_range(df['rooms'], contrato.ROOMS),
        'captura_ilegible_o_futura': captured.isna() | captured.gt(today),
        'coordenadas_fuera_de_caba': outside,
    }, index=df.index)


def soft_flags(df, operation, quality, precision, shared):
    """Una columna booleana por regla blanda (True = se marca)."""
    price_m2 = df['price'] / df['covered_area']
    pin = df['latitude'].notna() & df['longitude'].notna()
    return pd.DataFrame({
        'total_menor_cubierta': df['total_area_m2'].lt(df['covered_area']),
        'precio_m2_fuera_de_rango': (operation == 'venta') & ~in_range(price_m2, contrato.PRICE_PER_M2_USD),
        'pin_fuera_del_barrio': pin & quality.isna(),
        'pin_impreciso': precision.gt(PIN_PRECISO_M),
        'pin_compartido': shared.ge(PIN_COMPARTIDO),
    }, index=df.index)


def source_of(df):
    return df['id'].astype(str).str.split(':', n=1).str[0]


def examples(flags, ids, limit=5):
    """Hasta `limit` ids de ejemplo por regla que falla: alcanza para ir a mirarlos a la base."""
    return {rule: ids[flags[rule]].head(limit).tolist() for rule in flags.columns if flags[rule].any()}


def precision_band(precision):
    bands = pd.cut(precision, [0, 2, 15, PIN_PRECISO_M, 1_500, np.inf],
                   labels=['≤ 2 m', '≤ 15 m', '≤ 150 m', '≤ 1,5 km', '> 1,5 km'])
    return bands.cat.add_categories('sin pin').fillna('sin pin')


def check(df, operation='venta', shapes=None, today=None):
    """Columnas de pin (calidad, precisión, compartido) y el informe del contrato."""
    shapes = shapes or {}
    quality = pin_quality(df, shapes)
    precision = pin_precision_m(df['latitude'], df['longitude'])
    shared = pin_shared(df)
    hard = hard_flags(df, operation, today)
    soft = soft_flags(df, operation, quality, precision, shared)
    source = source_of(df)
    present = [f for f in FIELDS if f in df]
    report = {
        'operacion': operation, 'avisos': len(df),
        'por_fuente': source.value_counts().to_dict(),
        'duras': {rule: int(hard[rule].sum()) for rule in HARD},
        'duras_ejemplos': examples(hard, df['id']),
        'blandas': {rule: int(soft[rule].sum()) for rule in SOFT},
        'blandas_por_fuente': soft.groupby(source).sum().astype(int).T.to_dict(),
        'faltantes_pct_por_fuente': df[present].isna().groupby(source).mean().mul(100).round(1).T.to_dict(),
        'precision_pin_por_fuente': pd.crosstab(source, precision_band(precision)).T.to_dict(),
        'calidad_pin_verificada': bool(shapes),
    }
    columns = pd.DataFrame({'pin_calidad': quality, 'pin_precision_m': precision, 'pin_compartido': shared},
                           index=df.index)
    return columns, report


def validate(report):
    """Corta con un mensaje claro si alguna regla dura falla."""
    failed = {rule: n for rule, n in report['duras'].items() if n}
    if failed:
        detail = '; '.join(f'{HARD[r]}: {n} (p. ej. {", ".join(report["duras_ejemplos"].get(r, []))})'
                           for r, n in failed.items())
        raise ValueError(f'La base no cumple el contrato de datos. {detail}')


def compare(report, previous):
    """Cambios respecto del informe anterior: avisos y cada regla blanda."""
    if not previous or previous.get('operacion') != report['operacion']:
        return {}
    keys = ['avisos', *(f'blandas.{r}' for r in SOFT)]
    now = {'avisos': report['avisos'], **{f'blandas.{r}': report['blandas'][r] for r in SOFT}}
    before = {'avisos': previous.get('avisos', 0),
              **{f'blandas.{r}': previous.get('blandas', {}).get(r, 0) for r in SOFT}}
    return {k: now[k] - before[k] for k in keys}


def table(mapping, first='Fuente'):
    """Tabla markdown de {fila: {columna: valor}}."""
    frame = pd.DataFrame(mapping).T.fillna(0)
    header = f'| {first} | ' + ' | '.join(map(str, frame.columns)) + ' |'
    rule = '|' + '---|' * (len(frame.columns) + 1)
    body = [table_row(idx, row) for idx, row in frame.iterrows()]
    return '\n'.join([header, rule, *body])


def table_row(label, values):
    return f'| {label} | ' + ' | '.join(f'{v:g}' for v in values) + ' |'


def markdown(report, deltas):
    lines = [f'# Calidad de datos · {report["operacion"]}', '',
             f'Generado {report["generado_utc"]}. {report["avisos"]} avisos.', '', '## Reglas duras', '']
    lines += [f'- {HARD[r]}: **{n}**' for r, n in report['duras'].items()]
    lines += ['', '## Reglas blandas', '']
    lines += [f'- {SOFT[r]}: **{n}**' + (f' ({deltas[f"blandas.{r}"]:+d} desde el informe anterior)'
                                          if f'blandas.{r}' in deltas else '')
              for r, n in report['blandas'].items()]
    lines += ['', table(report['blandas_por_fuente'], 'Regla'), '',
              '## Precisión del pin (según los decimales publicados)', '',
              table(report['precision_pin_por_fuente'], 'Fuente'), '',
              '## Faltantes por fuente (%)', '', table(report['faltantes_pct_por_fuente'], 'Fuente'), '']
    if not report['calidad_pin_verificada']:
        lines += ['Sin capas del entorno: la regla «pin fuera del barrio» no se pudo verificar.', '']
    return '\n'.join(lines)


def main(argv=None):
    from entrenamiento.dataset import DEFAULT_DB, read_store  # import diferido: dataset importa este módulo

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--base', type=Path, default=DEFAULT_DB)
    parser.add_argument('--operacion', choices=contrato.OPERATIONS, default='venta')
    parser.add_argument('--barrios', type=Path, default=DEFAULT_BARRIOS)
    parser.add_argument('--salida', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if not args.base.exists():
        parser.exit(1, f'Error: no existe la base {args.base}\n')
    _, report = check(read_store(args.base), args.operacion, shapes_by_barrio(args.barrios))
    report['generado_utc'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    args.salida.mkdir(parents=True, exist_ok=True)
    json_path = args.salida / f'calidad-{args.operacion}.json'
    previous = json.loads(json_path.read_text(encoding='utf-8')) if json_path.exists() else None
    deltas = compare(report, previous)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    (args.salida / f'calidad-{args.operacion}.md').write_text(markdown(report, deltas), encoding='utf-8')
    failed = {r: n for r, n in report['duras'].items() if n}
    print(f'{report["avisos"]} avisos; reglas duras que fallan: {failed or "ninguna"}')


if __name__ == '__main__':
    main()
