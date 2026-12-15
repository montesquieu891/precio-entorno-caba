"""Preprocesamiento: lectura y escritura del CSV limpio y su paso a las variables del modelo.

El modelo guardado ya trae su propio codificador de categorías, aprendido en el entrenamiento: acá
no se ajusta nada, solo se renombran columnas, se filtra lo que el modelo admite (venta en USD) y se
convierten los tipos. Así los códigos de barrio no dependen del lote que llega a inferencia.
"""

import base64
import binascii
import io

import numpy as np
import pandas as pd

OPERATIONS = ('etl', 'eda', 'inferencia')

# Columnas del CSV limpio del ETL → nombres de las variables del modelo.
CLEAN_TO_MODEL = {
    'barrio': 'neighborhood', 'ambientes': 'rooms', 'moneda': 'currency',
    'superficie_cubierta_m2': 'covered_area', 'superficie_total_m2': 'total_area_m2',
    'latitud': 'latitude', 'longitud': 'longitude', 'fuente': 'agency',
}
REQUIRED = ['id', 'neighborhood', 'covered_area', 'rooms']


def read_input(actor_input):
    """Entrada del Actor → (operación, archivo en bytes, nombre del archivo crudo).

    El archivo llega solo por la entrada (`contenidoBase64`): el Actor no lee URLs ni otras fuentes.
    """
    operation = actor_input.get('operacion')
    if operation not in OPERATIONS:
        raise ValueError(f'operacion debe ser una de {", ".join(OPERATIONS)}.')
    if not actor_input.get('contenidoBase64'):
        raise ValueError('Falta contenidoBase64: el archivo entra solo por la entrada del Actor.')
    try:
        # Los saltos de línea que algunos codificadores agregan no son errores.
        content = base64.b64decode(''.join(actor_input['contenidoBase64'].split()), validate=True)
    except binascii.Error as error:
        raise ValueError('contenidoBase64 no es base64 válido.') from error
    return operation, content, actor_input.get('nombreArchivo') or 'avisos.json'


def to_records(df):
    """DataFrame → filas para el dataset, con None en lugar de NaN."""
    return df.astype(object).where(df.notna(), None).to_dict(orient='records')


def read_clean(content):
    """CSV limpio (bytes o texto) → DataFrame."""
    return pd.read_csv(io.BytesIO(content) if isinstance(content, bytes) else io.StringIO(content))


def csv_text(df):
    return df.to_csv(index=False, lineterminator='\n')


def validate(df, target=False, operation='venta'):
    """Contrato de entrada del modelo. Con `target`, también exige el objetivo y el grupo de partición.

    Venta: precios en USD (`currency`). Alquiler: el precio ya viene en pesos y la moneda publicada va en `moneda`,
    sin `currency`; así un modelo nunca recibe avisos de la otra operación.
    """
    required = REQUIRED + (['grupo', 'precio_m2'] if target else [])
    missing = set(required) - set(df)
    if missing or df.empty:
        raise ValueError(f'Entrada vacía o faltan columnas: {sorted(missing)}')
    if df[['id', 'neighborhood']].isna().any().any():
        raise ValueError('ID y barrio son obligatorios.')
    for c in ['covered_area', 'rooms'] + (['precio_m2'] if target else []):
        x = pd.to_numeric(df[c], errors='coerce')
        if not (np.isfinite(x) & (x > 0)).all():
            raise ValueError(f'{c} debe ser numérico, finito y positivo.')
    if target and df['grupo'].isna().any():
        raise ValueError('Todos los avisos deben tener grupo.')
    if operation == 'venta' and 'currency' in df and not df['currency'].eq('USD').all():
        raise ValueError('El modelo admite únicamente venta en USD.')
    if operation == 'venta' and 'moneda' in df:
        raise ValueError('Avisos de alquiler en pesos con un modelo de venta.')
    if operation == 'alquiler' and ('currency' in df or 'moneda' not in df):
        raise ValueError('El modelo de alquiler espera el precio en pesos y la moneda publicada en `moneda`.')
    if 'operation' in df and not df['operation'].eq(operation).all():
        raise ValueError(f'El modelo admite únicamente {operation}.')


# Variables que se derivan de otras columnas del aviso; se calculan igual al entrenar y al predecir.
# Errores de carga: el entrenamiento no ajusta esos avisos y el servicio no les da lectura (una superficie mal
# cargada abarata el m² y sería una falsa ganga). Las mismas reglas en los dos lados.
LOAD_ERROR_RULES = {
    'cubierta_menor_mitad_total': 'cubierta < 50 % de la total',
    'menos_12_m2_por_ambiente': 'menos de 12 m² cubiertos por ambiente',
    'precio_bajo_minimo': 'precio < mínimo de la operación (USD 25.000 en venta; ARS 100.000 por mes en alquiler)',
    'superficie_2_5_comparables': 'cubierta > 2,5 veces la mediana de su barrio y ambientes',
}


def area_medians(df):
    """Mediana de la superficie cubierta por barrio y ambientes, con claves 'barrio|ambientes' (para el artefacto)."""
    medians = df.groupby(['neighborhood', 'rooms'])['covered_area'].median()
    return {f'{barrio}|{int(rooms)}': float(v) for (barrio, rooms), v in medians.items()}


def load_error_flags(df, medians=None, min_price=25_000):
    """Una columna booleana por regla de `LOAD_ERROR_RULES`, más `error_de_carga`.

    `medians` son las medianas del entrenamiento (`area_medians`); sin ellas se calculan con el propio frame.
    `min_price` es el precio mínimo plausible en la moneda del modelo (el artefacto trae el suyo).
    """
    covered = pd.to_numeric(df['covered_area'], errors='coerce')
    rooms = pd.to_numeric(df['rooms'], errors='coerce')
    total = pd.to_numeric(df.get('total_area_m2', pd.Series(np.nan, index=df.index)), errors='coerce')
    price = pd.to_numeric(df.get('price', pd.Series(np.nan, index=df.index)), errors='coerce')
    if medians is None:
        reference = covered.groupby([df['neighborhood'], rooms]).transform('median')
    else:
        keys = df['neighborhood'].astype(str) + '|' + rooms.astype('Int64').astype(str)
        reference = keys.map(medians).astype(float)
    flags = pd.DataFrame({
        'cubierta_menor_mitad_total': covered.div(total).lt(0.5),
        'menos_12_m2_por_ambiente': covered.div(rooms.where(rooms > 0)).lt(12),
        'precio_bajo_minimo': price.lt(min_price),
        'superficie_2_5_comparables': covered.gt(2.5 * reference),
    }, index=df.index)
    flags['error_de_carga'] = flags.any(axis=1)
    return flags


# Cocientes que se calculan al vuelo. `expensas_m2` (expensas sobre m² cubiertos) es solo del modelo de alquiler:
# en venta las expensas faltan en la mayoría de las fuentes.
DERIVED = {'ratio_cubierta': ('covered_area', 'total_area_m2'), 'm2_por_ambiente': ('covered_area', 'rooms'),
           'expensas_m2': ('expenses', 'covered_area')}


def derived(df, names):
    """Agrega las variables derivadas pedidas que el frame no trae (cociente; NaN si falta un término)."""
    missing = [n for n in names if n in DERIVED and n not in df]
    if not missing:
        return df
    out = df.copy()
    empty = pd.Series(np.nan, index=out.index)
    for name in missing:
        top, bottom = DERIVED[name]
        den = pd.to_numeric(out.get(bottom, empty), errors='coerce')
        out[name] = pd.to_numeric(out.get(top, empty), errors='coerce') / den.where(den > 0)
    return out


def inputs(df, numeric, categorical):
    """Matriz de variables en el orden del modelo. Las opcionales ausentes quedan en NaN."""
    out = derived(df, numeric).reindex(columns=numeric + categorical).copy()
    for c in numeric:
        out[c] = pd.to_numeric(out[c], errors='coerce')
        if np.isinf(out[c]).any():
            raise ValueError(f'{c} contiene infinitos.')
    for c in categorical:
        out[c] = out[c].fillna('sin_dato').astype(str)
    return out


def model_frame(clean):
    """CSV limpio → (avisos en USD con nombres del modelo, cantidad que quedó afuera por moneda).

    Acepta también un CSV que ya traiga los nombres del modelo y variables de entorno
    (distancias, conteos, rasgos): las que estén presentes se usan tal cual.
    """
    frame = clean.rename(columns=CLEAN_TO_MODEL)
    # El ETL imputa para el dashboard (centro del barrio, superficie total = cubierta). El modelo se
    # entrenó con esos campos faltantes y los trata de forma nativa: se le devuelven como faltantes.
    if 'ubicacion_origen' in frame:
        imputed_pin = frame['ubicacion_origen'].ne('publicada')
        frame[['latitude', 'longitude']] = frame[['latitude', 'longitude']].mask(imputed_pin, np.nan)
    if 'superficie_total_imputada' in frame:
        imputed_area = frame['superficie_total_imputada'].astype(str).str.lower().eq('true')
        frame['total_area_m2'] = frame['total_area_m2'].mask(imputed_area, np.nan)
    if 'currency' in frame:
        usd = frame['currency'].eq('USD')
        skipped, frame = int((~usd).sum()), frame[usd]
    else:
        skipped = 0
    if frame.empty:
        raise ValueError('No hay avisos de venta en USD para estimar.')
    return frame.reset_index(drop=True), skipped
