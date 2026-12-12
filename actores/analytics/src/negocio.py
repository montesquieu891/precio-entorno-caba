"""Herramientas de negocio: qué hacer con las referencias y cómo llevarlas a Google Sheets.

**Decisión que apoya.** Quien busca o asesora revisa muchos avisos de un barrio. Comparar el USD/m²
publicado con la referencia del modelo ordena la revisión: primero los avisos claramente por debajo
de lo que se publica para inmuebles parecidos. La métrica de negocio del proyecto (minutos ahorrados
por revisión) se mide con el protocolo de `docs/validacion-inmobiliaria.md`; este módulo da la lista
priorizada y su resumen, no los minutos.

**Qué error importa.** Quien recibe la alerta es la persona que busca vivienda, y el error peor es la
*falsa ganga*: avisar algo que no está por debajo de lo que se publica para inmuebles parecidos. Por eso,
cuando el artefacto trae calibración, «debajo de la referencia» exige dos cosas:
1. que el aviso esté al menos 20 % por debajo (relevancia práctica), y
2. que su p-valor conformal sobreviva a Benjamini–Hochberg en la tanda con FDR ≤ 10 %.

El p-valor compara el residuo log(precio / referencia) del aviso con los residuos fuera de pliegue
del entrenamiento (de su fuente, si hay suficientes): es la proporción de avisos «normales» que
quedaron igual o más abajo. Con BH, de cada 10 avisos marcados se espera a lo sumo 1 que no sea una
anomalía de precio. Controla «precio anómalo dado lo observable», no «ganga real»: una anomalía puede
ser un defecto que el aviso no dice. Sin calibración (artefactos viejos) queda solo el umbral del 20 %.

Un aviso con un probable error de carga (`entrada.LOAD_ERROR_RULES`: por ejemplo 323 m² en un ambiente) queda
«sin lectura»: su m² sale barato por la superficie mal cargada, y marcarlo sería la falsa ganga más evidente.

Es una referencia de publicación, no una tasación, un precio de cierre ni una oportunidad garantizada.
"""

import numpy as np
import pandas as pd

# Pestañas de la planilla del dashboard, sin tildes (Make y Looker las leen mejor así).
SHEETS = ('resumen', 'barrios', 'ambientes', 'fuentes', 'distribucion', 'correlaciones')
PREDICTIONS_SHEET = 'predicciones'
THRESHOLD = 0.20
FDR = 0.10
BASIC_NUMERIC = ('covered_area', 'total_area_m2', 'rooms', 'latitude', 'longitude')
LABELS = ('debajo de la referencia', 'cerca de la referencia', 'encima de la referencia', 'sin lectura')
# Rango P10–P90 del modelo (solo para los tipos de unidad que cubrieron bien en avisos nuevos; ver inferencia).
RANGE_COLUMNS = ('tipo_unidad', 'rango_confiable', 'rango_bajo_usd_m2', 'rango_alto_usd_m2', 'rango_bajo_usd',
                 'rango_alto_usd')
NOTE = ('Referencia de publicación de venta en USD, no tasación ni precio de cierre. '
        'Delitos registrados como contexto aparte; no entran al modelo.')


def conformal_p(residual, sources, calibration):
    """p-valor conformal de cola inferior: (1 + #{residuos de calibración ≤ r}) / (n + 1).

    Usa los residuos de la fuente del aviso si el artefacto los trae; si no, los globales.
    """
    residual = np.asarray(residual, dtype=float)
    sources = np.asarray(sources, dtype=object)
    p = np.full(len(residual), np.nan)
    for source in pd.unique(sources):
        cal = np.asarray(calibration['por_fuente'].get(source, calibration['global']))
        rows = (sources == source) & np.isfinite(residual)
        p[rows] = (1 + np.searchsorted(cal, residual[rows], side='right')) / (len(cal) + 1)
    return p


def benjamini_hochberg(p, q=FDR):
    """Rechazos de Benjamini–Hochberg con tasa de falsos descubrimientos ≤ q (los NaN no cuentan)."""
    p = np.asarray(p, dtype=float)
    reject = np.zeros(len(p), dtype=bool)
    valid = np.flatnonzero(np.isfinite(p))
    if len(valid) == 0:
        return reject
    order = valid[np.argsort(p[valid], kind='stable')]
    passed = np.flatnonzero(p[order] <= q * np.arange(1, len(order) + 1) / len(order))
    if len(passed):
        reject[order[:passed[-1] + 1]] = True
    return reject


def compare_with_reference(clean, predictions, threshold=THRESHOLD, calibration=None, fdr=FDR):
    """Une cada referencia con su aviso y la compara con el USD/m² publicado."""
    columns = [c for c in ('ambientes', 'superficie_cubierta_m2', 'precio', 'precio_m2_usd', 'url') if c in clean]
    table = predictions.rename(columns={'neighborhood': 'barrio'}).join(
        clean.drop_duplicates('id').set_index('id')[columns], on='id')
    for c in ('precio_m2_usd', 'precio', 'url', 'probable_error_de_carga', *RANGE_COLUMNS):
        if c not in table:
            table[c] = np.nan
    published = pd.to_numeric(table['precio_m2_usd'], errors='coerce')
    residual = np.log(published / table['referencia_publicacion_usd_m2'])
    table['referencia_publicacion_usd_m2'] = table['referencia_publicacion_usd_m2'].round(0)
    table['referencia_publicacion_usd'] = table['referencia_publicacion_usd'].round(-3)
    ratio = published / table['referencia_publicacion_usd_m2'] - 1
    # La lectura sale del porcentaje que se muestra, para que −20,0 % nunca quede como «cerca».
    table['diferencia_pct'] = diff = (ratio * 100).round(1)
    suspicious = table['probable_error_de_carga'].fillna(False).astype(bool) if 'probable_error_de_carga' in table \
        else pd.Series(False, index=table.index)
    readable = diff.notna() & ~table['barrio_no_visto'].astype(bool) & ~suspicious
    below = diff <= -threshold * 100
    if calibration is not None:
        p = conformal_p(residual.where(readable), table['id'].astype(str).str.split(':').str[0], calibration)
        table['p_valor_conformal'] = np.round(p, 4)
        below &= benjamini_hochberg(p, fdr)
    table['lectura'] = np.select(
        [~readable, below, diff >= threshold * 100],
        [LABELS[3], LABELS[0], LABELS[2]], default=LABELS[1])
    order = ['id', 'barrio', 'ambientes', 'superficie_cubierta_m2', 'precio', 'precio_m2_usd',
             'referencia_publicacion_usd_m2', 'referencia_publicacion_usd', 'diferencia_pct', 'lectura',
             'p_valor_conformal', *RANGE_COLUMNS, 'probable_error_de_carga', 'barrio_no_visto', 'en_entrenamiento',
             'variables_numericas_faltantes', 'modelo_version', 'fecha_prediccion_utc', 'url']
    # Primero lo que conviene revisar: los avisos más por debajo de su referencia.
    rank = table['lectura'].map({label: i for i, label in enumerate(LABELS)})
    return (table.assign(_rank=rank).sort_values(['_rank', 'diferencia_pct'])
            .drop(columns='_rank').reindex(columns=order).reset_index(drop=True))


def to_review(table):
    """Avisos para revisar primero: los que quedan por debajo de su referencia, del más bajo al menos."""
    return table[table['lectura'] == LABELS[0]].sort_values('diferencia_pct').reset_index(drop=True)


def summary(table, bundle, skipped=0):
    """Resumen para el registro OUTPUT y el dashboard: conteos por lectura y el error que aplica."""
    report = bundle.get('report', {})
    enrichment = len([c for c in bundle['numeric'] if c not in BASIC_NUMERIC])
    basic_only = bool(enrichment) and float(table['variables_numericas_faltantes'].median()) >= enrichment
    counts = table['lectura'].value_counts()
    # Artefactos del protocolo único informan el MAE de la CV anidada; los anteriores, el de su prueba 80/20.
    mae = report.get('mae_procedimiento_cv', report.get('modelo_prueba', {}).get('mae'))
    basic_mae = report.get('mae_campos_basicos_cv', report.get('prueba_solo_campos_importador', {}).get('mae'))
    baseline_mae = report.get('mae_referencia_cv', report.get('baseline_prueba', {}).get('mae', 0))
    return {
        'avisos_estimados': int(len(table)),
        'fuera_por_moneda': int(skipped),
        **{label.replace(' de la referencia', '').replace(' ', '_'): int(counts.get(label, 0)) for label in LABELS},
        'pct_a_revisar_primero': round(100 * counts.get(LABELS[0], 0) / len(table), 1) if len(table) else 0.0,
        'umbral_pct': round(THRESHOLD * 100),
        'fdr_objetivo': FDR if 'p_valor_conformal' in table and table['p_valor_conformal'].notna().any() else None,
        'modelo_version': bundle.get('version', 'sin_version'),
        'solo_campos_basicos': basic_only,
        'mae_aplicable_usd_m2': round(basic_mae if basic_only and basic_mae else mae, 1) if mae else None,
        'mae_modelo_prueba_usd_m2': round(mae, 1) if mae else None,
        'mae_baseline_prueba_usd_m2': round(baseline_mae, 1) or None,
        'nota': NOTE,
    }


def cell(v):
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA:
        return ''
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.bool_, bool)):
        return 'si' if v else 'no'
    return v


def values(df):
    df = df.astype(object).where(df.notna(), None)
    return [list(df.columns)] + [list(map(cell, row)) for row in df.itertuples(index=False)]


def sheets_body(tables):
    """Cuerpo de `spreadsheets.values:batchUpdate`: una pestaña por tabla del EDA, desde A1."""
    data = [{'range': f'{name}!A1', 'majorDimension': 'ROWS', 'values': values(tables[name])} for name in SHEETS]
    return {'valueInputOption': 'RAW', 'data': data}


def predictions_body(table):
    """Cuerpo de `values:batchUpdate` para la pestaña de referencias."""
    return {'valueInputOption': 'RAW',
            'data': [{'range': f'{PREDICTIONS_SHEET}!A1', 'majorDimension': 'ROWS', 'values': values(table)}]}

