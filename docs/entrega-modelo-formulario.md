# Entregable Modelo · respuestas para el formulario

Borrador para copiar en el formulario «SIC - Capstone Project - Entregable Modelo». Revisado el 23/11/2026.

## Team

_Completar con el nombre del equipo._

## 2. Pipeline ETL + EDA (Make)

Escenario de Make «Precio y Entorno CABA - Pipeline Analytics» (9 módulos): https://us2.make.com/1056449/scenarios/7037544/edit

Captura del escenario y explicación de cada módulo: https://github.com/montesquieu891/precio-entorno-caba#flujo-de-datos-make-orquesta-apify-procesa

Recorrido: Google Drive (avisos crudos) → Apify ETL → Drive (CSV limpio) → Apify EDA → Google Sheets → Apify inferencia → Google Sheets → Looker Studio.

## 3. Datasets

Dataset limpio (post preprocessing, 3.806 avisos, 25 columnas, sin nulls):
https://drive.google.com/file/d/16FaAZXEAqSDZWNGVfYQTuH-xUSDIDAEo/view

Dataset de inferencia (pestaña «predicciones»: referencia del modelo, diferencia % y lectura de cada aviso):
https://docs.google.com/spreadsheets/d/1_3s-zpZAvhCGF1nu8WlSihdXZiIwQayb6C8Qk6NWLuM/edit

## 4. Modelo seleccionado (Apify)

Corrida de inferencia del Actor `precio-entorno-analytics` (23/11/2026, 3.806 avisos, SUCCEEDED), compartida en solo lectura para cualquiera con el link:

- Corrida en la consola de Apify: https://console.apify.com/view/runs/6hw5tjj51UHfgm5Wg
- Predicciones de los 3.806 avisos (CSV): https://api.apify.com/v2/key-value-stores/6wDRAXAkX9ouBQyRY/records/predicciones.csv
- Avisos para revisar primero (dataset, 566 avisos): https://api.apify.com/v2/datasets/SfwRleMvF8z06QvdK/items?format=csv
- Resumen de la inferencia: https://api.apify.com/v2/key-value-stores/6wDRAXAkX9ouBQyRY/records/RESUMEN_INFERENCIA

Código del Actor: https://github.com/montesquieu891/precio-entorno-caba/tree/main/precio_entorno/analytics

Modelo: HistGradientBoostingRegressor (scikit-learn 1.7.2) que estima el precio de publicación por m² en USD. El Actor no entrena: carga el modelo ya entrenado desde su carpeta y predice.

## 5. Métricas del modelo

Es un modelo de regresión (estima USD/m²), así que la performance se mide con R² y error en USD/m².

- **R² = 0,736** en la comparación de cinco modelos con validación anidada por grupos (3.806 avisos, 48 barrios): dentro del objetivo de 0,7–0,8. MAE de 402,6 USD/m² y error mediano del 11,8 %, un 31 % menos de error que comparar con la mediana del barrio (R² 0,407).
- Resto de los modelos: Random Forest 0,706, MLP 0,696, KNN 0,614 y Ridge 0,521.
- El modelo que corre en Apify da R² 0,689 en su prueba 80/20 (MAE 442,7; el 70 % de los avisos queda dentro de ±20 %).
- Con avisos publicados después del entrenamiento, el error sube a 528,7 USD/m² y el R² baja a 0,192. Sigue un 9 % mejor que la mediana del barrio. El R² cae sobre todo porque esa muestra es casi toda de un segmento angosto (2 ambientes en Caballito y Almagro) con poca variación de precios: hasta la referencia simple da R² 0,018.

Cómo mejorarlo:

1. **Más registros y más recientes:** reentrenar con las capturas posteriores al 9/11 y sumar avisos de los barrios con pocas observaciones (Puerto Madero, Belgrano, Colegiales concentran los errores más grandes).
2. **Enriquecer los datos:** los avisos nuevos llegan con una mediana de 11 variables faltantes (antigüedad, estado, cocheras, rasgos de la descripción). Completarlas en la captura recupera la mayor parte del error: sin esos datos, el MAE de prueba sube de 442,7 a 616. Es el caso de la corrida de Apify, que recibe el CSV limpio con los campos básicos: su resumen informa ese error aplicable de 616 USD/m². Sumar al ETL las distancias y los rasgos del entorno es la mejora más directa del pipeline.
3. **Corregir la subestimación:** el modelo queda por debajo del precio publicado en el 57 % de los avisos nuevos; reentrenar con datos recientes y limitar el peso del segmento de Zonaprop.
4. **Cambiar el modelo operativo por el ganador del benchmark** (HGB sobre log del precio, R² 0,736) y validarlo con una captura reservada.

## 6. Pitch

**Lüga: elegí el barrio antes que el departamento.**

Quien busca su primer departamento en CABA pasa semanas saltando entre portales que muestran miles de avisos y ningún contexto: no sabe si un precio es razonable para la zona, qué hay a la vuelta ni si vale la pena visitar. Termina comparando a mano, en planillas, y llega tarde a los buenos avisos.

Lüga empieza por el barrio. La persona carga su presupuesto, la superficie y lo que le importa (subte, plazas, escuelas, ruido), y ve en un mapa dónde le rinde la plata y qué hay alrededor, con los delitos registrados como contexto, nunca como una calificación. Al elegir un barrio, guarda la búsqueda y recibe por correo cada aviso nuevo que encaja, con una lectura: si está por debajo, cerca o por encima de lo que se publica para departamentos parecidos.

Detrás hay datos reales y un modelo validado: 3.806 avisos de inmobiliarias autorizadas y Zonaprop en 48 barrios, el Mapa del Delito y datos abiertos de la Ciudad. Un pipeline en Make y Apify limpia los datos, arma el dashboard en Looker Studio y corre el modelo (R² 0,736, un 31 % menos de error que la mediana del barrio). En la última corrida separó 566 avisos para revisar primero.

El modelo de negocio es simple: explorar es gratis; el seguimiento de 30 días cuesta ARS 13.000, y con acompañamiento humano, ARS 42.000. Con unas 10 ventas por mes cubre sus costos. El próximo paso es validarlo con 20 personas reales: si 5 o más pagan, Lüga sigue.

## 7. GitHub

https://github.com/montesquieu891/precio-entorno-caba

Antes de entregar, mergear el PR 40 (https://github.com/montesquieu891/precio-entorno-caba/pull/40): trae el README con el flujo, la captura de Make, el Actor, las funciones, el contrato, las métricas y el costo.
