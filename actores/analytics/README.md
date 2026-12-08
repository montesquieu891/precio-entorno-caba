# Lüga · Actor de Analytics (ETL, EDA e inferencia)

Actor de Apify del capstone de Lüga. Make lo llama tres veces por corrida:
1. **etl**: recibe los avisos de venta crudos de un catálogo autorizado y devuelve un CSV limpio, con los delitos registrados de su barrio.
2. **eda**: recibe el CSV limpio y devuelve las tablas del dashboard (Google Sheets y Looker Studio).
3. **inferencia**: recibe el CSV limpio y devuelve una referencia de precio de publicación por aviso, calculada con el modelo ya entrenado.

Los precios son de **publicación**: no son tasaciones ni precios de cierre. Los delitos son **contexto**: hechos registrados en el Mapa del Delito de CABA durante 2025, contados por barrio.

## Estructura

```
main.py                 orquesta: lee la entrada de Apify, llama a la etapa y publica sus salidas
src/
  etapas.py             qué produce cada operación (etl, eda, inferencia) y qué se publica
  entrada.py            entrada del Actor, CSV limpio y su paso a las variables del modelo
  limpieza.py           avisos crudos + delitos por barrio → CSV limpio y reporte de calidad
  eda.py                tablas del dashboard
  inferencia.py         carga del modelo (ruta anclada, con control de huella) y predicción
  negocio.py            lectura de negocio de las referencias y cuerpos para Google Sheets
  modelo/               modelo.joblib y evaluacion.json, ya entrenados
  referencias/          delitos_barrio.json: el Mapa del Delito 2025 resumido por barrio
precio_entorno/         contrato.py: cómo se lee y se valida un aviso, compartido con el resto de Lüga
.actor/                 actor.json, input_schema.json, Dockerfile y requirements.txt
```

## Entrada y salida

Solo se usa la entrada del Actor (`Actor.get_input`):
- `operacion`: `etl`, `eda` o `inferencia`;
- `contenidoBase64`: el archivo en base64;
- `nombreArchivo`: solo para `etl`, porque la extensión indica cómo se lee.

Las salidas van a lugares de Apify:
- el dataset (`Actor.push_data`);
- el almacén de la corrida (`OUTPUT`, el CSV limpio o los cuerpos para Sheets);
- un almacén con nombre (`precio-entorno-pipeline`), donde el ETL deja su reporte de calidad para la EDA.

El Actor no hace pedidos de red ni lee ni escribe archivos fuera de sus artefactos.

## Modelo

`src/inferencia.py` carga `Path(__file__).resolve().parent / 'modelo/modelo.joblib'`:
- si el archivo no está, lanza `FileNotFoundError`;
- antes de `joblib.load`, controla el SHA-256 y la versión de scikit-learn contra `evaluacion.json`;
- junto con el modelo carga su catálogo, `referencias/delitos_barrio.json`: el resumen por barrio con el que el ETL calcula las variables de delitos que el modelo espera.

El Actor **no entrena**. El entrenamiento, la comparación de modelos y la publicación de los artefactos viven en el repositorio del producto:
- [`entrenamiento/`](https://github.com/montesquieu891/precio-entorno-caba/tree/main/entrenamiento);
- `python -m precio_entorno.apify_analytics empaquetar`.

## Origen

Este Actor se desarrolla en [montesquieu891/precio-entorno-caba](https://github.com/montesquieu891/precio-entorno-caba), en `actores/analytics/`. Este repositorio es una copia exacta de lo que se sube a Apify. Se genera con:

```
python -m precio_entorno.apify_analytics exportar --destino <carpeta>
```
