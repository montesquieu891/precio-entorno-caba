"""Inferencia: carga el modelo ya entrenado y estima la referencia de publicación de cada aviso.

No entrena, no reajusta y no itera por lotes: recibe el CSV limpio entero y lo pasa una vez por el
pipeline guardado (codificador + el modelo elegido por el protocolo único). El artefacto se entrena fuera del
Actor (`python -m entrenamiento.entrenar entrenar`) y se publica en esta carpeta con
`python -m precio_entorno.apify_analytics empaquetar`: queda en `modelo/modelo.joblib`, junto con
`modelo/evaluacion.json`. El Actor no lo crea ni lo descarga: lo lee de ahí.

Antes de cargarlo se controla que el archivo exista, que su SHA-256 coincida con el de
`evaluacion.json` y que la versión de scikit-learn sea la del entrenamiento.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
import sklearn

from .entorno import with_poi
from .entrada import inputs, model_frame, validate

# Artefactos dentro de la carpeta del Actor, anclados a este archivo: el modelo, su evaluación y el resumen
# de delitos por barrio con el que el ETL agrega columnas de contexto (los delitos no entran al modelo).
MODELO = Path(__file__).resolve().parent / 'modelo/modelo.joblib'
EVALUACION = Path(__file__).resolve().parent / 'modelo/evaluacion.json'
DELITOS = Path(__file__).resolve().parent / 'referencias/delitos_barrio.json'


def check(model_bytes, report):
    """Falla si el artefacto no es el evaluado o si scikit-learn no es la versión del entrenamiento."""
    if hashlib.sha256(model_bytes).hexdigest() != report.get('artefacto_sha256'):
        raise ValueError('La huella del modelo no coincide con la evaluación.')
    if report.get('sklearn') != sklearn.__version__:
        raise ValueError(f"El modelo se entrenó con scikit-learn {report.get('sklearn')} y este entorno tiene "
                         f'{sklearn.__version__}: regenerá el modelo o fijá la versión.')


def load():
    """Modelo publicado en la carpeta del Actor → bundle listo para predecir.

    El bundle trae también `delitos_barrio`: el resumen por barrio del Mapa del Delito con el que el ETL
    agrega delitos registrados como contexto. Los delitos no entran al modelo: no superaron al placebo.
    """
    if not MODELO.exists():
        raise FileNotFoundError(f'Falta el modelo en {MODELO}: publicalo con '
                                '`python -m precio_entorno.apify_analytics empaquetar`.')
    if not EVALUACION.exists():
        raise FileNotFoundError(f'Falta {EVALUACION}: se publica junto con el modelo.')
    if not DELITOS.exists():
        raise FileNotFoundError(f'Falta {DELITOS}: se publica junto con el modelo.')
    check(MODELO.read_bytes(), json.loads(EVALUACION.read_text(encoding='utf-8')))
    bundle = joblib.load(MODELO)
    bundle['delitos_barrio'] = json.loads(DELITOS.read_text(encoding='utf-8'))
    return bundle


def predict(bundle, df):
    """Avisos con nombres del modelo → referencia de publicación en USD/m² y en USD.

    Las variables de entorno se recalculan con los puntos que trae el artefacto, igual que en el
    entrenamiento. `en_entrenamiento` marca los avisos que el modelo ya vio al ajustarse.
    """
    validate(df)
    df = with_poi(df, bundle.get('referencias_poi'))
    x = inputs(df, bundle['numeric'], bundle['categorical'])
    pred = bundle['model'].predict(x)
    out = df[['id', 'neighborhood']].copy()
    out['referencia_publicacion_usd_m2'] = pred
    out['referencia_publicacion_usd'] = pred * pd.to_numeric(df['covered_area'])
    out['barrio_no_visto'] = ~df['neighborhood'].isin(bundle['barrios'])
    out['variables_numericas_faltantes'] = x[bundle['numeric']].isna().sum(axis=1)
    out['en_entrenamiento'] = df['id'].isin(set(bundle.get('ids_entrenamiento', ())))
    out['modelo_version'] = bundle.get('version', 'sin_version')
    out['fecha_prediccion_utc'] = datetime.now(timezone.utc).isoformat()
    return out


def predict_clean(clean, bundle):
    """CSV limpio del ETL → (predicciones de los avisos en USD, cantidad que quedó afuera por moneda)."""
    frame, skipped = model_frame(clean)
    return predict(bundle, frame), skipped
