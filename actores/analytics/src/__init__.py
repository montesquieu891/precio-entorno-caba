"""Lógica del Actor «precio-entorno-analytics»: ETL, EDA e inferencia, sin entrenamiento.

`main.py` solo orquesta la entrada y salida de Apify. La lógica está en un módulo por etapa:

- `etapas.py`: qué produce cada operación (etl, eda, inferencia) y qué se publica.
- `limpieza.py`: avisos crudos + delitos por barrio → CSV limpio y reporte de calidad.
- `entrada.py`: entrada del Actor, lectura y escritura del CSV limpio y su paso a las variables del modelo.
- `eda.py`: tablas del dashboard a partir del CSV limpio.
- `inferencia.py`: carga del modelo ya entrenado (ruta anclada, con control de huella) y predicción.
- `negocio.py`: lectura de negocio de las referencias y cuerpos para Google Sheets.

Artefactos ya hechos, publicados con `python -m precio_entorno.apify_analytics empaquetar`:
`modelo/modelo.joblib` y `modelo/evaluacion.json` (el entrenamiento vive en `entrenamiento/` y nunca
entra en el Actor) y `referencias/delitos_barrio.json` (el Mapa del Delito resumido por barrio).
"""
