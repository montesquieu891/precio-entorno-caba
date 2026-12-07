"""Entrenamiento y evaluación de modelos de Lüga, fuera de cualquier Actor.

Todo lo que ajusta un modelo (`.fit`) vive acá:

- `modelo.py`: dataset del modelo (avisos + entorno) y la referencia por comparables.
- `comparar_modelos.py`: seis modelos con la misma partición agrupada.
- `benchmark_inmobiliario.py`: benchmark auditado con validación anidada.
- `entrenar.py`: entrena el modelo operativo y guarda `modelo.joblib` y `evaluacion.json` con su huella.

El Actor de analytics nunca importa este paquete: recibe el modelo ya entrenado en su carpeta
(`actores/analytics/src/modelo/`), publicado con `python -m precio_entorno.apify_analytics empaquetar`.
"""
