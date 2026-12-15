# Lüga

El [Colab integral con resultados ejecutados](notebooks/capstone_integral_colab.ipynb) incluye tablas, nueve figuras, conclusiones de los cinco modelos y el anexo de evaluación temporal. Se puede leer sin ejecutar ni subir datos. [Abrir en Google Colab](https://colab.research.google.com/github/montesquieu891/precio-entorno-caba/blob/main/notebooks/capstone_integral_colab.ipynb). Ver [modos de ejecución y guía](docs/colab-integral.md).

Prototipo local de búsqueda inmobiliaria. Una persona ingresa sus preferencias, compara barrios, guarda una búsqueda y recibe una alerta cuando aparece un aviso que coincide. Los delitos registrados se muestran como contexto y se analizan por separado para el capstone.

El [plan de entrega del capstone](docs/plan-capstone.md) reúne el cronograma de la profesora, las evidencias del repositorio y los pendientes para Analytics, Inference y la defensa comercial.

La [entrega de entrenamiento e inferencia del 18/11](docs/entrega-inferencia.md) documenta el ajuste de HistGradientBoosting, la comparación contra baseline, las métricas técnicas y de negocio, las predicciones en Streamlit y la estimación de costos. Incluye comandos para reproducir sin extracciones nuevas.

El [ANOVA de precios por barrio](docs/anova-barrios.md) compara medias de publicación con Welch y documenta supuestos, tamaño de efecto y comparaciones por pares con ajuste de Holm.

La [memoria matemática](docs/memoria-matematica.md) fundamenta los cinco modelos, sus transformaciones, la validación y el ANOVA. La [auditoría estadística](docs/auditoria-estadistica.md) identifica la comparación principal y sus diferencias con el prototipo operativo. La skill del proyecto está en `.agents/skills/auditoria-estadistica-capstone/`.

La [entrega de Producto 1 del 12/11](docs/entrega-12-11.md) incluye la auditoría de cumplimiento, muestras analíticas, diccionario, guion de demo y acciones de cierre por rol.

La [guía del flujo de trabajo](docs/flujo-de-trabajo.md) conecta la operación del producto con Analytics, Inference y el seguimiento en Trello.

El [trabajo por hacer (JTBD)](docs/jtbd.md) describe el progreso que busca quien se muda dentro de CABA, con sus dimensiones funcional, emocional y social, las alternativas que compiten por ese trabajo y qué falta validar. La [guía de entrevistas](docs/guia-entrevistas.md) tiene 12 preguntas sobre hechos pasados para confirmarlo. El [plan de design sprint](docs/sprint-confianza.md) prueba si la gente confía en la comparación con avisos parecidos que llega en la alerta.

El [plan de crecimiento](docs/plan-de-crecimiento.md) reúne la estrategia, los precios publicados, los costos y el plan semana a semana para la web, el negocio y las formas de cobrar.

## Flujo de datos: Make orquesta, Apify procesa

```mermaid
flowchart LR
  D1["Google Drive<br/>avisos crudos"] --> M{{"Make<br/>Pipeline Analytics"}}
  M -->|etl| A["Apify · Actor<br/>precio-entorno-analytics"]
  A -->|CSV limpio| D2["Google Drive<br/>02_limpio"]
  D2 --> M
  M -->|eda · inferencia| A
  A -->|tablas y referencias| S["Google Sheets"]
  S --> L["Looker Studio"]
```

**Escenario de Make** «Precio y Entorno CABA - Pipeline Analytics»: 9 módulos, a pedido. Baja los avisos de Drive, llama tres veces al Actor de Apify (ETL, EDA e inferencia) y carga los resultados en la planilla que lee Looker Studio.

![Escenario «Pipeline Analytics» en el editor de Make: Drive, HTTP a Apify (ETL), Drive, Drive, HTTP a Apify (EDA), Sheets, Sheets, HTTP a Apify (inferencia) y Sheets](docs/img/make/escenario-pipeline-analytics.png)

**Actor de Apify** `precio-entorno-analytics`:

| | |
| --- | --- |
| Qué es | Un solo Actor privado, en Python 3.13 con el SDK de Apify, que hace las tres etapas del análisis. Make lo llama por `run-sync` y recibe el resultado en la misma respuesta |
| Dónde | Cuenta 2 de Apify: `peerless_anorthite~precio-entorno-analytics` (ID `enW521Ne2ayG3JKZL`) |
| Código | [`actores/analytics/`](actores/analytics/): `main.py` solo orquesta (get_input → etapas → push_data), la lógica está en `src/` y la configuración en `.actor/` |
| Entrada | `operacion` (`etl`, `eda` o `inferencia`) y el archivo en `contenidoBase64`. Los datos entran solo por la entrada, con el SDK: no descarga nada |
| Salida | `etl`: CSV limpio sin nulls. `eda`: seis tablas para Sheets. `inferencia`: referencia de publicación de cada aviso y la lista para revisar primero |
| Modelo | HistGradientBoosting ya entrenado, versionado en la carpeta del Actor (`src/modelo/modelo.joblib`, ruta anclada a `__file__`). El Actor no entrena: verifica que exista, su huella y la versión de scikit-learn, y predice |
| Delitos | Resumen por barrio del Mapa del Delito 2025, también en su carpeta (`src/referencias/`), armado desde el archivo oficial verificado |
| Costo | Prueba del 23/11/2026: ETL, EDA e inferencia, unos USD 0,0055 las tres corridas. Detalle de la inferencia en [Costo de una corrida de inferencia](#costo-de-una-corrida-de-inferencia) |
| Cómo correrlo | `python -m precio_entorno.apify_analytics empaquetar` publica el modelo entrenado y los delitos en la carpeta del Actor; `subir --account 2` lo sube y construye; `probar` corre las tres etapas como Make. En Make: **Run once** en el escenario |

El detalle de cada módulo, el código del Actor y cómo publicarlo están en [Pipeline Analytics con Make, Apify y Looker Studio](#pipeline-analytics-con-make-apify-y-looker-studio) y en [docs/pipeline-analytics.md](docs/pipeline-analytics.md).

## Estructura del repositorio

```text
precio-entorno-caba/
├── actores/analytics/             # Actor de Apify de analytics, una carpeta cerrada
│   ├── main.py                    # Solo orquesta: get_input → src/etapas → push_data
│   ├── src/                       # etapas, limpieza (ETL), entrada, entorno, eda, inferencia, negocio
│   │   ├── modelo/                # modelo.joblib y evaluacion.json ya entrenados (versionados)
│   │   └── referencias/           # Delitos por barrio, resumidos del archivo oficial
│   └── .actor/                    # actor.json, input_schema.json, Dockerfile, requirements.txt
├── entrenamiento/                 # Todo lo que ajusta modelos (.fit); nunca entra a un Actor
│   ├── dataset.py                 # Dataset desde la base: una fila por aviso, precio de primera vista
│   ├── evaluar.py                 # Protocolo único: CV anidada agrupada y prueba hacia adelante
│   ├── entrenar.py                # Reajusta el procedimiento y guarda el artefacto con su huella
│   ├── ablacion.py                # Ablación por grupos de variables y variables candidatas
│   ├── ciclo.py                   # Reentrenamiento por tirada con compuerta campeón/retador
│   ├── modelo.py                  # Dataset del modelo y referencia por comparables
│   ├── comparar_modelos.py        # Seis modelos con la misma partición
│   └── benchmark_inmobiliario.py  # Benchmark auditado de cinco familias
├── precio_entorno/                # Paquete de Python del producto
│   ├── apify_analytics.py         # Publica el modelo en el Actor, lo sube, lo construye y lo prueba
│   ├── make_pipeline.py           # Crea o actualiza el escenario de Make
│   ├── api.py                     # Servidor de la interfaz web
│   └── ...                        # Importación, alertas, entorno, radar, ANOVA
├── .actor/                        # Actor de alertas: captura de inmobiliarias autorizadas
├── web/                           # Interfaz web con el mapa (HTML, JS y CSS)
├── app.py                         # App de Streamlit para importar datos y probar la actualización
├── notebooks/                     # Colab integral, benchmark y EDA
├── data/
│   ├── fixtures/                  # Datos ficticios para la demo y las pruebas
│   ├── raw/                       # Capturas autorizadas y Mapa del Delito (fuera de Git)
│   └── processed/                 # Salidas, modelo entrenado y capas del mapa (fuera de Git)
├── docs/                          # Metodología, entregas, negocio y capturas (docs/img/)
├── reports/                       # Resultados del benchmark y de la validación temporal
├── scripts/                       # Tareas programadas, Colab y despliegue
└── tests/                         # 345 pruebas de Python (unittest) y 50 de JS (node --test tests/*.cjs)
```

## Funciones del pipeline

| Etapa | Función | Entrada | Salida | Qué hace |
| --- | --- | --- | --- | --- |
| Entrada | [`entrada.read_input`](actores/analytics/src/entrada.py) | Entrada del Actor | Operación y archivo en bytes | Valida la operación y decodifica `contenidoBase64`. Rechaza cualquier otra fuente |
| ETL | [`limpieza.etl`](actores/analytics/src/limpieza.py) | Avisos crudos (JSON o CSV) y delitos por barrio | CSV limpio (25 columnas, sin nulls) y reporte de calidad | Valida avisos, deja la captura más reciente, marca posibles duplicados entre fuentes, imputa y marca nulls, suma delitos por barrio |
| ETL | [`eda_delitos.barrio_summary`](precio_entorno/eda_delitos.py) | `delitos_2025.csv` oficial | Resumen por barrio (JSON) | Corre fuera del Actor al subirlo: totales por barrio y SHA-256 del archivo |
| EDA | [`eda.eda`](actores/analytics/src/eda.py) | CSV limpio | Seis tablas | Resumen, barrios, ambientes, fuentes, distribución y correlaciones para el dashboard |
| Preprocessing | [`entrada.model_frame`](actores/analytics/src/entrada.py) | CSV limpio | Avisos en USD con los nombres del modelo | Renombra, deja solo venta en USD y devuelve como faltantes las imputaciones del dashboard. No ajusta nada |
| Inferencia | [`inferencia.load`](actores/analytics/src/inferencia.py) | Carpeta `modelo/` del Actor | Modelo listo para predecir | Verifica SHA-256 y versión de scikit-learn antes de cargar |
| Inferencia | [`inferencia.predict_clean`](actores/analytics/src/inferencia.py) | CSV limpio y modelo | Referencia por aviso | Una sola pasada por el pipeline guardado: referencia en USD/m² y en USD |
| Negocio | [`negocio.compare_with_reference`](actores/analytics/src/negocio.py) | Avisos y referencias | Tabla ordenada con lectura | Diferencia % y lectura (debajo, cerca o encima, con umbral de ±20 %) |
| Negocio | [`negocio.to_review`](actores/analytics/src/negocio.py) | Tabla con lectura | Lista para revisar primero | Los avisos debajo de la referencia, del más bajo al menos |
| Salida | [`negocio.sheets_body`](actores/analytics/src/negocio.py) y `predictions_body` | Tablas | Cuerpo de `values:batchUpdate` | Lo que Make escribe en Google Sheets |

**Modelo seleccionado: HistGradientBoosting.** Se compararon cinco familias con validación anidada por grupos sobre 3.806 avisos de 48 barrios ([memoria matemática](docs/memoria-matematica.md), [resultados auditados](reports/benchmark-auditado/resultados.md)):

| Modelo | MAE (USD/m²) | R² | MdAPE |
| --- | ---: | ---: | ---: |
| **HistGradientBoosting** | **402,6** | **0,736** | **11,8 %** |
| Random Forest | 418,3 | 0,706 | 12,1 % |
| MLP | 443,9 | 0,696 | 13,1 % |
| KNN | 467,7 | 0,614 | 13,1 % |
| Ridge | 524,5 | 0,521 | 15,5 % |
| Mediana de comparables (referencia) | 585,6 | 0,407 | 17,1 % |

Es el benchmark del 18/11, con su propia partición y sin la prueba con avisos nuevos. El modelo de venta publicado hoy se mide con el protocolo único sobre 7.887 avisos: R² 0,741 y MAE 404,2 USD/m² (ver [Métricas](#métricas)). Las dos cifras no se restan, porque salen de muestras distintas.

Por qué: tuvo el menor error en las tres métricas, maneja de forma nativa los faltantes y las categorías (barrio, inmobiliaria), y entrena en segundos. Random Forest quedó cerca, con más error y casi el doble de tiempo por pliegue (12,2 s contra 6,9 s); MLP y KNN tuvieron más error; Ridge, lineal, no capta las interacciones entre superficie, ubicación y barrio. El modelo que usa el Actor es un HGB operativo (pérdida absoluta, 300 iteraciones, tasa 0,05, 21 variables numéricas y 2 categóricas), entrenado fuera del Actor con `python -m entrenamiento.entrenar entrenar`.

## Contrato del actor de inferencia

Entrada (`operacion: "inferencia"`):

| Campo | Dirección | Tipo | Descripción |
| --- | --- | --- | --- |
| `operacion` | entrada | string | `"inferencia"` (también acepta `etl` y `eda`) |
| `contenidoBase64` | entrada | string (base64) | CSV limpio del ETL. Columnas obligatorias: `id`, `barrio`, `superficie_cubierta_m2`, `ambientes`. Usa `moneda`, `latitud`, `longitud`, `superficie_total_m2` y `fuente` si vienen. Solo entra venta en USD |

Salida (una fila por aviso en `OUTPUT` y `predicciones.csv`; el dataset guarda solo los que conviene revisar primero):

| Campo | Dirección | Tipo | Descripción |
| --- | --- | --- | --- |
| `id`, `barrio`, `ambientes`, `superficie_cubierta_m2`, `precio`, `precio_m2_usd`, `url` | salida | string / número | Datos del aviso, tal como llegaron |
| `referencia_publicacion_usd_m2` | salida | float | Referencia de publicación del modelo, en USD/m² |
| `referencia_publicacion_usd` | salida | float | La misma referencia por la superficie cubierta, en USD |
| `diferencia_pct` | salida | float | USD/m² publicado frente a la referencia, en % |
| `lectura` | salida | string | `debajo de la referencia` (−20 % o menos), `cerca`, `encima` (+20 % o más) o `sin lectura` |
| `barrio_no_visto` | salida | bool | El barrio no estaba en el entrenamiento: no se da lectura |
| `variables_numericas_faltantes` | salida | int | Cuántas de las 21 variables numéricas faltaron en el aviso |
| `modelo_version`, `fecha_prediccion_utc` | salida | string | Versión del modelo (`1d4013afcf906e8c`) y momento de la predicción |

Además, `RESUMEN_INFERENCIA` trae los conteos por lectura y el error que aplica al lote. La referencia es un precio de publicación esperado para inmuebles parecidos, no una tasación ni un precio de cierre.

## Métricas

**De los modelos (medidas).** Son modelos de **regresión**: estiman el precio de publicación por m², así que se miden con error absoluto en esa unidad y con un intervalo de confianza por bootstrap de edificios, no con accuracy. Cada modelo tiene su **tarjeta** en [docs/tarjetas/](docs/tarjetas/README.md), con datos, métricas e IC, cobertura del rango, limitaciones y uso permitido. Se regeneran desde los informes con `python -m entrenamiento.tarjetas`.

| Modelo | CV anidada agrupada: MAE [IC 95 %] | R² (comparables) | Contra la mediana de comparables | Avisos nuevos en el mercado: MAE (n) | ΔMAE hacia adelante [IC 95 %] |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Venta](docs/tarjetas/modelo-venta.md), USD/m² | 404,2 [388,9–420,2] · MdAPE 11,3 % | 0,741 (0,391) | 633,9 → 404,2 (−36 %) | 434,5 (1.067, desde el 29/11) | −194,9 [−234,8; −156,7] |
| [Alquiler](docs/tarjetas/modelo-alquiler.md), ARS/m² por mes | 3.795,8 [3.668,7–3.940,8] · MdAPE 11,3 % | 0,666 (0,347) | 5.445,9 → 3.795,8 (−30 %) | 3.571,6 (974, desde el 29/11) | −1.132,5 [−1.366,5; −918,9] |

El rango P10–P90 deja afuera, en avisos nuevos, el 9,2 % por debajo y el 9,5 % por encima en venta, y el 12,9 % y el 10,5 % en alquiler (lo nominal es 10 % por cola). Desde el 14/12, los avisos nuevos incluyen los de Zonaprop: antes la prueba hacia adelante no veía ninguno, y medía con 267 avisos en venta y 53 en alquiler ([datos](docs/datos.md)). La alerta de alquiler se calibra con los avisos nuevos de la validación temporal interna: en avisos nuevos, el 5,6 % [4,3–7,2 %] tiene p < 0,05 (prometido: 5 %). Con los residuos de la CV daría 7,1 % [5,7–8,9 %], más falsas gangas que las anunciadas ([detalle](docs/modelo-alquiler.md)). En venta, la alerta sigue con la CV y marca el 4,5 % [3,4–5,9 %]. El [emparejador de duplicados](docs/tarjetas/emparejador.md) tiene una precisión de 0,967 [0,883–1,000]. El [índice por barrio](docs/tarjetas/indice-barrios.md) compara la misma unidad estándar en los 48 barrios, con su IC. El [notebook de reproducción](notebooks/reproduccion.ipynb) rehace todo desde las bases y compara las cifras.

**R² y por qué alquiler queda debajo de venta.** Los informes miden con MAE; el R² de la tabla sale de las mismas predicciones fuera de pliegue (`predicciones_oof.csv`), con todos los avisos. Sin los errores de carga sube a 0,751 en venta y 0,677 en alquiler. Alquiler es un problema más difícil, no un modelo peor: la mediana de comparables también explica menos (0,347 contra 0,391) y el error relativo es el mismo (MdAPE 11,3 % en los dos).

- **Reentrenamiento de alquiler del 14/12** (de 5.602 a 16.684 avisos ajustados). Sobre los mismos 5.600 avisos que evaluaron los dos modelos, el R² pasa de 0,547 a 0,607 y el MAE de 3.407,6 a 3.283,5 ARS/m². En la muestra completa el salto parece mayor (0,658), pero en parte es porque la muestra nueva tiene más dispersión de precios (desvío de 11.064 ARS/m² contra 8.076).
- **Por qué cuesta más (diagnóstico del 15/12).** Los avisos en dólares son el 23 % y cargan el 77 % del error cuadrático; el 10 % más caro, el 62 %, y Puerto Madero solo, el 34 %. El R² en pesos premia acertar los alquileres de lujo y temporarios: en escala log, que pesa igual al aviso típico, es 0,699. Un modelo por moneda empeora (−0,003) y los precios de los vecinos no pasan la regla (ΔMAE −31,0 [−66,1; 4,0]).
- **Expensas, amueblado y temporario (desde el 15/12).** El 85 % de los avisos de alquiler trae expensas, y el modelo no las usaba. Ahora entran como `expensas_m2`, junto con si el aviso es amueblado o temporario: se leen del título y la descripción en cada captura, y en los avisos viejos de Zonaprop, del título que trae la URL (`python -m precio_entorno.rasgos_titulo`). Con el protocolo completo, el MAE baja de 3.909,7 a 3.795,8 ARS/m² (ΔMAE pareado −113,8 [−150,1; −79,6]) y el R² sube de 0,648 a 0,666 (+0,018 [0,010; 0,026]). Quitar las expensas sube el error 72,7 [40,8; 102,5]; quitar amueblado y temporario, 34,0 [19,5; 49,2]. En avisos nuevos el error casi no cambia (3.590,1 → 3.571,6). Detalle en [docs/modelo-alquiler.md](docs/modelo-alquiler.md#expensas-amueblado-y-temporario-en-el-modelo-15122026).

**De negocio (definidas, todavía no medidas).**

| Cliente | Métrica principal | Umbral | Dónde |
| --- | --- | --- | --- |
| Persona que busca departamento | % de quienes reciben el correo gratis y pagan | 5 de 20 (≥ 25 %) en 7 días | [Experimento concierge](docs/experimento-concierge.md) |
| Inmobiliaria | Minutos netos ahorrados por revisión frente a su método | ≥ 5 min (cubre una cuota de USD 39; con 10 min, ROI del 105 %) | [Pricing](docs/pricing.md), [validación](docs/validacion-inmobiliaria.md) |

Lo que ya se mide del lado del producto: la inferencia deja 566 de 3.806 avisos (14,9 %) para revisar primero.

## Costo de una corrida de inferencia

Corrida del 23/11/2026 en Apify sobre 3.806 avisos (`6hw5tjj51UHfgm5Wg`):

| | |
| --- | --- |
| Tiempo | 7,6 s de ejecución; 11 s de punta a punta con `run-sync` |
| Memoria y CPU | 1.024 MB asignados (≈ 0,25 vCPU en Apify), 151 MB de pico. Sin GPU |
| Unidades de cómputo | 0,0021 CU |
| Costo en Apify | USD 0,0035 por corrida, con el guardado del dataset y los registros |
| Costo por 1.000 avisos | ≈ USD 0,001 |
| Costo del pipeline completo | ETL + EDA + inferencia ≈ USD 0,0055 por corrida; Make usa 9 operaciones de las 1.000 mensuales del plan Free |

No incluye el entrenamiento, que se hace fuera del Actor (28,6 s en un equipo local), ni nuevas extracciones de avisos.

## Ejecutar en Windows

Desde la carpeta `precio-entorno-caba`, en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Abrir la dirección local que indique Streamlit. La primera carga crea la base en `data/local/demo.sqlite3` y agrega el lote inicial de avisos ficticios. El panel solo carga datos: para comparar barrios y ver alertas, usar la interfaz web.

### Interfaz web

La interfaz para quien busca departamento es una página propia, con la lista de barrios a la izquierda y el mapa de CABA a la derecha. Usa las mismas bases que Streamlit, que queda para importar datos y probar la actualización.

```powershell
.\.venv\Scripts\python.exe -m precio_entorno.api
```

Abrí http://127.0.0.1:8000. La API corre solo en la computadora local y su documentación está en http://127.0.0.1:8000/api/docs. El mapa necesita las capas de `data/processed/entorno/`, que se generan con `python -m precio_entorno.entorno`.

- **Filtros:** la barra de arriba elige comprar o alquilar, el presupuesto, la superficie, los ambientes y lo que te importa del entorno. Los cambios se aplican al escribir.
- **Mapa de la ciudad:** cada barrio tiene un tono según cuántos avisos encajan. Al pasar el cursor por un barrio en la lista, se resalta en el mapa, y al revés.
- **Ficha del barrio:** al elegir un barrio, el mapa se acerca y la lista pasa a ser su ficha, con el entorno, los avisos que encajan y el botón **Crear alerta**. Los botones sobre el mapa encienden y apagan cada capa.
- **Datos de ejemplo y reales:** el selector de arriba a la derecha cambia de base. En los datos de ejemplo, una franja avisa que los avisos y los delitos son ficticios.
- **Registros cerca del aviso:** en datos reales, **Ver registros cerca** abre radios de 250, 500 y 1.000 m para avisos con pin preciso. Se separan robos y hurtos, día y noche, con comparación anual y persistencia. Se usan los CSV anuales oficiales locales y se muestra la advertencia de revisión del informe ejecutivo de 2025. Ver [metodología y límites](docs/mapa-registros.md).
- **Celular:** el mapa ocupa la pantalla y la lista sube desde abajo.

El diseño está descripto en [docs/ui.md](docs/ui.md).

## Recorrido de la demo

1. Mantener los filtros iniciales y comparar Caballito, Almagro y Villa Crespo.
2. Elegir Caballito y guardar la búsqueda.
3. Importar el lote nuevo. Aparece una alerta para el aviso que coincide.
4. Importar el mismo lote de nuevo. La alerta anterior sigue disponible y no se genera otra.

Los precios, avisos y conteos de delitos de la demo son ficticios. Las alertas se ven en la app. La actualización automática y el correo quedan para la integración real.

## Importar archivos autorizados

1. Abrí **Datos reales**. Esta opción usa `data/local/real.sqlite3`. La demo usa `data/local/demo.sqlite3` y tiene sus propias búsquedas y alertas.
2. En **Importá datos locales**, indicá el nombre de un único catálogo autorizado, seleccioná el CSV o JSON de departamentos vigentes en venta y confirmá el acceso. Revisá las filas incorporadas, duplicadas y descartadas, y los faltantes e inválidos por campo.
3. Compará barrios con tus filtros, elegí uno y guardá la búsqueda. Importá un lote posterior del mismo catálogo. Cada ID nuevo compatible genera una alerta por búsqueda. Volver a importar ese ID conserva la primera observación y la alerta existente. Los lotes agregan avisos al historial local. La app aún no actualiza precios ni da de baja avisos ausentes de una captura posterior.
4. Cargá el CSV oficial del [Mapa del Delito de CABA](https://data.buenosaires.gob.ar/dataset/delitos). Cada archivo válido reemplaza el contexto anterior y queda identificado por nombre y SHA-256. Elegí barrio y mes para ver los hechos registrados por tipo y franja. La suma usa la columna de cantidad. Solo se muestra cero si hay filas válidas que lo respaldan. Un barrio y mes sin filas válidas figura sin cobertura observada.

### Formato del catálogo

El CSV lleva encabezados y admite coma, punto y coma o tabulación. Para decimales, usá punto o coma sin separador de miles. En un CSV separado por comas, entrecomillá los decimales escritos con coma. El JSON en UTF-8 admite una lista de objetos o un objeto con una lista `listings`.

| Campo requerido | Alias admitidos | Validación |
| --- | --- | --- |
| `listing_id` | `id` | Identificador estable dentro del catálogo |
| `url` | `enlace` | Enlace HTTP o HTTPS sin credenciales |
| `captured_at` | `fecha_captura` | Fecha o fecha y hora ISO 8601 |
| `price` | `precio` | Importe publicado entre USD 10.000 y 10.000.000 |
| `currency` | `moneda` | USD, U$S o US$ |
| `covered_area_m2` | `covered_area`, `superficie_cubierta` | Superficie cubierta entre 10 y 2.000 m² |
| `rooms` | `ambientes` | Entero entre 1 y 20 |
| `neighborhood` | `barrio` | Barrio de CABA |

Además, el precio por m² cubierto debe quedar entre USD 200 y 20.000. Un importe escrito con separador de miles, como `105.000`, se lee como 105 y se descarta por inválido. Los campos opcionales son `total_area_m2` (`superficie_total`, entre 10 y 10.000 m²), `latitude` (`latitud`, `lat`), `longitude` (`longitud`, `lon`) y `location_accuracy_m` (`precision_m`). Si incluís `source` o `fuente`, debe coincidir con el catálogo indicado. Prepará el archivo solo con departamentos residenciales en venta. La app cuenta un pin como utilizable si ambas coordenadas caen en el rectángulo aproximado de CABA y el catálogo declara una precisión de hasta 100 m. En esta etapa el cruce se hace por barrio.

El cargador de delitos admite encabezados como `id-mapa`, `fecha`, `barrio`, `tipo_delito`, `franja_horaria` y `cantidad`, y sus variantes `id_mapa`, `tipo`, `franja` y `cantidad_registrada`. Conserva la fecha del hecho y muestra las franjas faltantes como «Sin dato». El resumen corresponde a las filas válidas del archivo cargado.

Los archivos `data/fixtures/avisos_prueba.csv` y `data/fixtures/delitos_prueba.csv` son ficticios. Las pruebas los cargan en bases temporales. Si querés probar el formulario con esos archivos, usá una copia de la carpeta del proyecto para mantener la base real reservada al catálogo autorizado.

## Antes del piloto real

Confirmar el acceso a un único catálogo. La prioridad es Zonaprop con autorización, con la API oficial de Mercado Libre o un catálogo cedido por una inmobiliaria como alternativas. Después, probar hasta 50 avisos de Caballito y Almagro con tope de USD 5 en una sola cuenta, dentro del presupuesto total de USD 25. Medir cuántos avisos quedan aptos, los duplicados, la calidad de los pines y el costo por aviso usable. Cargar el CSV oficial y documentar su cobertura. Para el capstone, preparar entre 700 y 2.000 registros válidos y unas diez variables interpretables por dataset después de limpiar.

### Piloto Zonaprop con Apify

El piloto usa [Expandí tu Marca para Zonaprop](https://apify.com/expanditumarca/real-estate-lead-generator-market-analysis-zonaprop). Desde PowerShell, ejecutá el dry-run local sin token ni solicitudes a Apify.

```powershell
python -m precio_entorno.run_pilot --dry-run
```

El [archivo de preparación](docs/apify-piloto-input.json) contiene dos búsquedas de departamentos en venta y la plantilla del detalle. El actor no admite filtrar por ambientes en la búsqueda. El piloto toma hasta 25 enlaces únicos por barrio y conserva los avisos de dos ambientes después de consultar el detalle con `scrape-single`. Puede quedar por debajo de 50 avisos aptos. Los proxies quedan desactivados y una corrida fallida detiene el proceso.

El presupuesto autorizado para el piloto es USD 5 en una sola cuenta. El dry-run permite reproducir esa configuración con `--budget-usd 5`. Para un actor en modalidad FREE, el cliente verifica que el tope mensual de Apify de la cuenta elegida sea igual o inferior al presupuesto. Los límites enviados por corrida y el costo informado se registran por separado.

La ejecución real requiere autorización de Zonaprop para consultar su catálogo con este actor y un token de Apify en el entorno (`APIFY_TOKEN`) o en `.env`. El `.env` puede tener varias cuentas, cada una con un tope de USD 5, en líneas `APIFY_TOKEN_1`, `APIFY_TOKEN_2`, etc., o como tokens sueltos. Cada corrida usa una sola cuenta. Si hay más de una, elegila con `--account`, según el orden del archivo. La suma de todas las cuentas no debe superar los USD 25. Los términos generales del portal restringen el uso de herramientas de búsqueda externas. El comando verifica el esquema, la tarifa y el límite aplicable antes de crear una corrida.

```powershell
python -m precio_entorno.run_pilot --execute --authorized-direct-access --budget-usd 5 --account 1 --output data/raw/piloto-zonaprop-cuenta1
```

Usá una carpeta `--output` nueva en cada corrida. La de la primera prueba, `data/raw/piloto-zonaprop/`, conserva el registro de los HTTP 403.

La ejecución escribe en `data/raw/piloto-zonaprop/` los resultados crudos limitados a campos inmobiliarios, el JSON adaptado, el resumen de calidad y un registro con IDs, estados y costos informados. Si la carpeta ya existe, se detiene para evitar una segunda corrida accidental. Ante una interrupción, usá `corridas.json` y Apify Console para recuperar el dataset existente.

Cargá `avisos.json` desde **Datos reales** con el catálogo `zonaprop`. Se conservan precio, moneda y coordenadas cuando están disponibles. El cruce se hace por barrio y los pines sin precisión declarada quedan como aproximados. También podés cargar el CSV o JSON de un catálogo autorizado desde el mismo formulario.

### Zonaprop con el actor de igolaizola

Zonaprop autorizó por escrito la consulta automatizada. Desde el 8 de noviembre de 2026, sus avisos se obtienen con el actor [igolaizola/zonaprop-scraper](https://apify.com/igolaizola/zonaprop-scraper) y entran al catálogo consolidado `inmobiliarias-autorizadas` con el prefijo `zonaprop:`. Sin `--ejecutar`, el comando solo muestra el plan y el costo estimado:

```powershell
python -m precio_entorno.zonaprop_apify --barrios Caballito Almagro --max-avisos 25
```

```powershell
python -m precio_entorno.zonaprop_apify --barrios Caballito Almagro --max-avisos 25 --cuenta 1 --tope-usd 0.5 --ejecutar --autorizacion-confirmada
```

- **Costo:** la tarifa es de USD 0,001 por aviso y USD 0,001 por ficha de detalle. Antes de cada corrida, el comando verifica que la tarifa no haya subido. Cada corrida lleva `maxTotalChargeUsd`, y el total de una ejecución no puede superar los USD 5 de la cuenta.
- **Volver a ver la base (`--sin-ficha --max-avisos 0`):** lee solo el listado, a USD 0,001 por aviso, y trae todos los avisos de cada barrio. Para los avisos ya cargados, la importación solo actualiza la última vista, el estado y el precio. `--usar-resto` achica la última corrida de cada cuenta a su saldo. El saldo de cada cuenta suma lo cobrado por evento, porque el uso que informa Apify llega con minutos de atraso.
- **Barrios grandes (`--partir-ambientes`):** el portal devuelve como mucho unos 1.000 avisos por búsqueda. Con esta opción, cada barrio se busca en tramos de 1, 2, 3 y 4 o más ambientes. El registro marca con `tope_portal` las búsquedas que llegaron al máximo.

```powershell
python -m precio_entorno.zonaprop_apify --barrios Caballito Palermo --operacion alquiler --max-avisos 0 --sin-ficha --partir-ambientes --tope-usd 1 --usar-resto --cuentas 5 --margen-usd 0.1
```

- **Avisos nuevos (`--max-avisos 25 --sin-ficha --importar`):** lee los 25 avisos más recientes de cada barrio y los importa a la base, con las alertas de las búsquedas guardadas. El registro guarda `max_avisos`, y con eso `entrenamiento.dataset` cuenta como nuevos en el mercado los avisos que la base no conocía. Así entran a la prueba hacia adelante de los modelos, que antes no veía ningún aviso nuevo de Zonaprop. Una lectura de barrios completos (`--max-avisos 0`) cuenta como stock. Cuesta unos USD 1,20 por operación (48 barrios × 25 avisos).

```powershell
python -m precio_entorno.zonaprop_apify --barrios todos --operacion venta --max-avisos 25 --sin-ficha --importar --tope-usd 0.1 --usar-resto --cuentas 4 --margen-usd 0.1
```

- **Privacidad:** el actor devuelve el nombre, los correos y los teléfonos del anunciante. El adaptador nunca los escribe: solo guarda los campos del contrato en `avisos.json`, junto con el registro de costos en `registro.json`.
- **Piloto del 8 de noviembre de 2026:**
  - **Captura:** 25 departamentos en venta por barrio en Caballito y Almagro, con ficha, en la cuenta 1 de Apify, por unos USD 0,05.
  - **Validación:** pasaron 49 de 50 avisos. El que falta no tenía superficie cubierta.
  - **Datos:** todos traen coordenadas con visibilidad «exacta» según Zonaprop, y 42 traen expensas. La mediana es de 2.423 USD/m².
  - **Ubicación:** `data/raw/zonaprop-venta-piloto-20261108/`. Los avisos ya están cargados en `data/local/real.sqlite3`.
- **Captura completa del 8 de noviembre de 2026:** se corrieron los 48 barrios oficiales en venta y en alquiler, con hasta 50 avisos con ficha por barrio. El comando rotó entre cuentas antes de que alguna se acercara a USD 5. Montserrat, Núñez y Nueva Pompeya se buscan como «Monserrat», «Nuñez» y «Pompeya», que son los nombres que reconoce Zonaprop; con `--barrios todos`, el comando ya los usa.

  | Operación | Leídos | Nuevos en la base | Barrios | Costo aproximado | Carpetas |
  | --- | ---: | ---: | ---: | ---: | --- |
  | Venta | 2.359 | 2.223 | 48 | USD 4,75 | `data/raw/zonaprop-venta-20261108/` y `-reintento/` |
  | Alquiler | 2.142 | 2.042 | 48 | USD 3,90 | `data/raw/zonaprop-alquiler-20261108/` y `-reintento/` |

  En venta, 49 avisos ya estaban cargados por el piloto. Los descartados no tenían superficie o tenían valores fuera de rango. En alquiler entraron 1.797 avisos en pesos y 245 en dólares. Con las cuatro cuentas, el gasto de Apify del mes quedó en USD 18,43 de USD 25.

### Exportaciones de EcomScrape

El [input de EcomScrape](docs/apify-ecomscrape-input.json) limita la búsqueda a 25 resultados por barrio y desactiva los proxies y reintentos. El actor anterior recibió HTTP 403 en ambos barrios. La corrida de EcomScrape queda pendiente de que Zonaprop habilite el acceso directo desde Apify.

Si ya tenés una exportación autorizada de este actor, podés convertirla localmente. Usá la fecha efectiva de captura en ISO 8601. El archivo adaptado excluye datos del anunciante y se carga en **Datos reales** con el catálogo `zonaprop`.

```powershell
python -m precio_entorno.ecomscrape_export data/raw/ecomscrape.json --captured-at 2026-11-07 --output data/raw/avisos-ecomscrape.json
```

## Comprar o alquilar

Al entrar, la app pregunta **¿Qué querés hacer?: Comprar o Alquilar**. Cada operación tiene su propio catálogo, su base, sus búsquedas y sus alertas, en la demo y en los datos reales:

| Operación | Catálogo | Base real | Precio |
| --- | --- | --- | --- |
| Comprar | `inmobiliarias-autorizadas` | `data/local/real.sqlite3` | Precio publicado en USD |
| Alquilar | `inmobiliarias-alquiler` | `data/local/real-alquiler.sqlite3` | Alquiler mensual publicado en ARS o en USD, sin expensas |

- **Moneda:** en alquiler se elige la moneda de la búsqueda. La comparación y las alertas usan solo los avisos publicados en esa moneda, sin convertir pesos a dólares.
- **Expensas:** se muestran cuando la inmobiliaria las publica.
- **Captura de alquileres de inmobiliarias:** del 7 de noviembre de 2026. Trajo 440 avisos de RE/MAX, Century 21 y Migliorisi, de los que 394 son válidos: 269 en pesos y 125 en dólares, en 37 barrios.
- **Captura de Mob:** del 8 de noviembre de 2026, en `data/raw/mob-alquiler-20261108/`. Mob, un portal de alquileres de dueños, autorizó la lectura de su sitio. Se leyeron 871 departamentos en 417 pedidos, sin bloqueos, y 835 pasaron la validación: 503 en pesos y 332 en dólares, en 31 barrios. Los otros 36 se descartaron, sobre todo por superficie faltante.
- **Base de alquiler:** suma 3.271 avisos, 2.042 de ellos de Zonaprop, con los 48 barrios cubiertos. La base de venta tiene 3.807 avisos.

```powershell
python -m precio_entorno.inmobiliarias --operacion alquiler --autorizacion-confirmada
```

```powershell
python -m precio_entorno.inmobiliarias --sitios mob --operacion alquiler --max-avisos 1300 --autorizacion-confirmada
```

Mob no publica ventas: en `--operacion venta` el sitio se saltea sin hacer pedidos. El servidor solo entrega los primeros 20 avisos de cada listado, así que el adaptador recorre las páginas de listado de Capital Federal del sitemap. Una captura completa tarda unos 21 minutos. El detalle está en [docs/datos.md](docs/datos.md).

## Mapa del entorno

En **1. Qué estás buscando**, la pregunta **¿Qué te importa del entorno?** permite elegir subte, plazas y parques, escuelas de un nivel, salud, ruido y riesgo hídrico. Cada elección suma columnas descriptivas a la comparación de barrios. Las capas no se combinan en un puntaje y el orden de la tabla sigue siendo el de las coincidencias.

Después de elegir un barrio, el mapa abre centrado en él con las mismas capas encendidas. Los botones de **Capas del mapa** encienden o apagan cada una: estaciones de subte por línea, plazas y parques, escuelas del nivel elegido, CeSAC y hospitales, ruido diurno o nocturno, áreas de prevención por riesgo hídrico y delitos registrados. Al pasar el cursor por un elemento se ve su detalle. Debajo del mapa están la leyenda, la advertencia de cada capa, la ficha del barrio y las fuentes.

Para activar los puntos de **Estacionamiento**, descargá el GeoJSON de [Garajes Comerciales de Buenos Aires Data](https://data.buenosaires.gob.ar/dataset/garajes-comerciales), guardalo como `data/raw/badata-entorno/garajes-comerciales.geojson` y ejecutá `python -m precio_entorno.entorno`. Después elegí un barrio y activá la capa en el mapa: muestra los garajes de toda la ciudad, así que al desplazar el mapa aparecen los de otros barrios. El inventario indica ubicaciones registradas. Los cupos y abonos se consultan con el operador. La columna **Cocheras** usa la cantidad que informa cada aviso y distingue un cero explícito de un dato faltante.

El filtro **Recreación** de «Lo que me importa» suma la capa de cines, teatros, museos y centros culturales de OpenStreetMap, cada tipo con su color. La ficha y la lista de barrios cuentan cuántos hay de cada tipo, y la recreación también pesa en los barrios parecidos. La captura va en `data/raw/osm-recreacion-AAAAMMDD/recreacion.json`. Las capas **Clubes** (clubes de barrio y polideportivos de la Ciudad) y **Gimnasios** (OpenStreetMap) muestran toda la ciudad. La ficha de cada barrio cuenta cuántos hay y lista las **líneas de colectivo** que pasan por él. La capa **Colectivos** las dibuja en el mapa, cada una con su color. Al tocar una línea, en la ficha o en el mapa, se dibuja su recorrido completo. Los recorridos salen del GTFS oficial, cuyo calendario es de 2019, así que conviene confirmarlos. Para regenerarlos, guardá el GTFS en `data/raw/colectivos-gtfs-AAAAMMDD/colectivos-gtfs.zip`, los clubes en `data/raw/badata-entorno/` y los gimnasios en `data/raw/osm-gimnasios-AAAAMMDD/gimnasios.json`, y corré `python -m precio_entorno.entorno`. Detalle en [docs/datos.md](docs/datos.md#capas-del-entorno-buenos-aires-data).

En datos reales, la ficha del barrio suma **Localizar estacionamientos** y **Cocheras en alquiler mensual**. Las dos buscan en todo el barrio o en un radio de 300, 500 o 1.000 m desde la ubicación del navegador, el centro del mapa o un aviso. El mapa suma un botón para centrarlo en tu ubicación. Las cocheras salen de un catálogo autorizado importado en `data/local/cocheras.json`; para un alquiler, la búsqueda desde un aviso suma vivienda y cochera por mes. Importación, verificación de periodicidad y límites: [docs/cocheras.md](docs/cocheras.md).

- **Ruido:** nivel exterior típico de cada celda de 100 m según el Mapa de Ruido 2025. El mapa oficial cubre sobre todo calles y veredas. Los cortes de 70 dBA de día y 65 dBA de noche son descriptivos.
- **Delitos:** hechos registrados por celda de 200 m en el mes y el tipo elegidos. La capa lee el CSV cargado en la base desde `data/raw/` y verifica que su SHA-256 coincida. En la demo no se mapean, porque sus delitos son ficticios.
- **Unidad geográfica:** el barrio oficial de CABA. Las columnas describen el barrio, no un aviso, porque los pines de los avisos no declaran su precisión.

Las capas se generan una vez con los archivos de `data/raw/badata-entorno/` y `data/raw/badata-poi/`. El proceso tarda alrededor de un minuto:

```powershell
python -m precio_entorno.entorno
```

El mismo comando cuenta por barrio los restaurantes, cafés y bares de la captura de OpenStreetMap más reciente (`data/raw/osm-AAAAMMDD/`). La ficha los muestra con la cita «© colaboradores de OpenStreetMap». Con `--sin-osm` se omiten.

El detalle de cada fuente está en [docs/datos.md](docs/datos.md#capas-del-entorno-buenos-aires-data).

### Barrios parecidos

La ficha de cada barrio sugiere 3 barrios con un entorno parecido, para descubrir opciones que la persona no tenía en cuenta. Primero van los que tienen avisos que encajan con la búsqueda.

- **Qué compara:** solo el entorno. Entran estaciones de subte, espacio verde, escuelas del nivel elegido y salud pública (las cuatro por superficie), ruido de día, riesgo hídrico y gastronomía de OSM. Los precios y los delitos no entran en la comparación.
- **Cómo:** cada capa se lleva a una escala de 0 a 1 entre el mínimo y el máximo de CABA, logarítmica para las densidades. Lo que la persona marcó en «Me importa» pesa doble.
- **Qué muestra:** no hay puntaje. Cada sugerencia dice en qué se parece («Ruido de día: 84 % y 82 % en Almagro») y en qué difiere («Más espacio verde: 2,4 contra 0,2 en Almagro»). Como información aparte, da la mediana de los avisos que encajan y la diferencia con el barrio elegido.

Lo calcula `precio_entorno/parecidos.py` y lo sirve `/api/barrios/{barrio}/parecidos`, con los mismos filtros que `/api/barrios` más `prefs` y `nivel`.

### Cada aviso frente a avisos parecidos

La tabla de avisos tiene la columna «Frente a parecidos». Compara el precio publicado por m² cubierto de cada aviso con el de los avisos vigentes del mismo barrio, operación y moneda, aunque no encajen con el filtro de la persona.

- **Parecidos:** ±1 ambiente y superficie cubierta ±25 %. Si el aviso declara antigüedad, se usan los que declaran ±10 años, siempre que haya al menos 8; si no, se compara sin antigüedad y se avisa. En Zonaprop, 0 años cuenta como no informado, porque puede ser el valor por defecto del portal. Los posibles duplicados entre fuentes (mismos ambientes, m² y precio redondeado a miles) cuentan una vez, con el mismo criterio que el modelo.
- **Qué muestra:** «Más bajo que la mayoría» si queda debajo del primer cuartil de los parecidos, «Más alto que la mayoría» si queda arriba del tercero y «En línea» en el medio, más la diferencia con la mediana y cuántos parecidos hay. Con menos de 8 parecidos dice «Pocos parecidos». No hay puntaje ni la palabra «oportunidad».
- **Qué no es:** una tasación. Compara precios de publicación y no dice cuánto vale la propiedad ni si conviene.

Lo calcula `precio_entorno/comparables.py` y viaja en el campo `comparacion` de cada aviso de `/api/barrios/{barrio}/avisos`. Con la base real del 19/11, el 92 % de los avisos de venta y el 86 % de los de alquiler tienen suficientes parecidos.

### Dónde comer (Google Places)

La ficha del barrio muestra los restaurantes, cafés y bares más valorados en Google. Los datos salen de la API oficial de Places (New), nunca de una extracción de Google Maps. La sección aparece solo con datos reales y con la clave configurada.

- **Cuándo consulta:** solo cuando la persona toca «Ver los más valorados en Google» o cambia el tipo de lugar. Cada consulta hace hasta 2 llamadas de Text Search Enterprise.
- **Qué guarda:** nada de Google. Las calificaciones no se guardan ni se cachean, no se dibujan en el mapa y no alimentan el modelo.
- **Qué muestra:** los lugares dentro del barrio con al menos 200 reseñas, ordenados por calificación. Si no hay, ofrece bajar el mínimo a 50.

Para habilitarla:

1. Crear un proyecto de Google Cloud con facturación activa y habilitar Places API (New). Lleva tarjeta, aunque el uso quede dentro del tramo gratis.
2. Poner una cuota diaria en la consola (por ejemplo, 30 llamadas por día) y una alerta de presupuesto.
3. Copiar la clave en `.env` como `GOOGLE_MAPS_API_KEY`. Opcional: `PRECIO_ENTORNO_LUGARES_TOPE_MES`, el tope mensual de llamadas, que por defecto es 900, debajo de las 1.000 gratis.

El servidor cuenta cada llamada por mes en `data/local/lugares-consumo.sqlite3`, fuera de Git, y deja de consultar al llegar al tope. Las reglas de Google que dan forma a la sección están en [docs/ui.md](docs/ui.md#dónde-comer-google-places-en-vivo).

## Captura de inmobiliarias autorizadas

RE/MAX, Century 21 y Migliorisi autorizaron la lectura de sus sitios. Sus avisos forman un único catálogo consolidado, `inmobiliarias-autorizadas`. El ID de cada aviso lleva el prefijo de su inmobiliaria, por ejemplo `remax:…`.

```powershell
python -m precio_entorno.inmobiliarias --max-avisos 600 --autorizacion-confirmada
```

- **Acceso educado:** el cliente usa Scrapling sin cabeceras de sigilo, sin suplantar la huella del navegador y sin proxies. Se identifica como proyecto académico, respeta robots.txt, espera 3 segundos entre pedidos y se detiene ante un bloqueo, un desafío o una respuesta 429.
- **Solo campos del contrato:** nunca copia datos de agentes ni de contacto.
- **Salida:** escribe `avisos.json` y `registro.json` en una carpeta nueva de `data/raw/`. Cargá `avisos.json` en **Datos reales** con el catálogo `inmobiliarias-autorizadas`.
- **Autorizaciones:** guardalas por escrito fuera de Git.

El piloto del 7 de noviembre de 2026 capturó 50 avisos por inmobiliaria en `data/raw/inmobiliarias-piloto-consolidado/`: 138 de 150 pasan la validación y no hubo duplicados entre inmobiliarias. RE/MAX y Century 21 traen coordenadas sin precisión declarada; Migliorisi no trae coordenadas.

## Puntos de interés con Apify

`python -m precio_entorno.osm_apify` muestra el plan de extracción de OpenStreetMap: categorías, cuenta de Apify y tope de gasto de cada corrida. Agregá `--ejecutar` para correrlo. Cada corrida usa una sola cuenta, verifica la tarifa vigente y respeta un tope de puntos y de USD. La extracción del 7 de noviembre de 2026 costó USD 9,09 y está en `data/raw/osm-20261107/`. Parques, escuelas y hospitales se completaron con datasets oficiales gratuitos de Buenos Aires Data, que se convierten con `python -m precio_entorno.badata_poi`. El modelo usa ambas fuentes:

```powershell
python -m entrenamiento.modelo data/raw/inmobiliarias-20261107/avisos.json --catalogo inmobiliarias-autorizadas --pines-aproximados --osm data/raw/osm-20261107 data/processed/poi-badata
```

Con esos puntos de interés, el modelo inmobiliario alcanza su mejor error (488 USD/m² en la partición de prueba) y los delitos registrados ya no aportan. El detalle está en [docs/datos.md](docs/datos.md) y [docs/modelo.md](docs/modelo.md).

## Informe exploratorio de avisos

El [informe de avisos](docs/eda-avisos.md) describe la calidad de la captura, la composición del catálogo, los precios publicados por barrio y ambientes, y la oferta compatible según el presupuesto. Para regenerarlo:

```powershell
python -m precio_entorno.eda_avisos data/raw/inmobiliarias-20261107
```

## EDA de oportunidades (Colab)

El notebook [`notebooks/eda_oportunidades.ipynb`](notebooks/eda_oportunidades.ipynb) explora los datos reales pensando en la app: confianza de la mediana por barrio, qué mueve el USD/m² dentro de un barrio, umbrales de presupuesto, barrios parecidos y más accesibles, avisos por debajo de sus comparables, relación precio/alquiler y posibles duplicados con precio distinto. Cada sección cierra con una propuesta para la app. Son precios de publicación, no tasaciones.

1. Generar el paquete de datos, que queda en `data/processed/eda-colab/eda_bundle.zip` (fuera de Git, sin contactos de anunciantes):

   ```powershell
   python -m precio_entorno.eda_colab
   ```

2. Abrir el notebook en Colab y subir el .zip cuando lo pida, o dejarlo en `MyDrive/precio-entorno-caba/`. Localmente, lo encuentra solo.

El notebook se genera desde `notebooks/build_eda_oportunidades.py`: editar ese archivo y volver a correrlo. El tipo de cambio de la sección de alquiler (`TC_ARS_POR_USD`) es un supuesto que hay que actualizar.

## Informe exploratorio de delitos

El [informe](docs/eda-delitos.md) analiza los CSV oficiales de 2024 y 2025 por tipo, mes, franja y barrio. Todavía no hay datos publicados de 2026. Para regenerar sus tablas y gráficos con todos los `data/raw/delitos_20*.csv`:

```powershell
python -m precio_entorno.eda_delitos
```

## Evaluación del modelo

> Resultado vigente: las [tarjetas de los modelos](docs/tarjetas/README.md) (venta: HGB, MAE 404,2 USD/m² y R² 0,741 en CV anidada agrupada; alquiler: HGB, MAE 3.795,8 ARS/m² por mes y R² 0,666). Esta sección y la siguiente documentan las corridas exploratorias anteriores, del 8 y el 14 de noviembre.

El [pipeline del modelo](docs/modelo.md) cruza los avisos con los delitos de los 12 meses previos a cada captura, por barrio y en un radio de 500 m cuando el pin lo permite. Compara el MAE en USD/m² de la mediana de comparables, un modelo inmobiliario y el mismo modelo con entorno, con la misma partición por aviso, y lo contrasta con un placebo. Con la base ampliada del 8 de noviembre de 2026 (3.806 avisos: inmobiliarias, Clarín y Zonaprop), el cruce por barrio no muestra ningún aporte de los delitos registrados. Con pines aproximados, el pequeño aporte inicial desaparece al sumar transporte, parques, hospitales, escuelas y gastronomía cercanos. Los posibles duplicados entre fuentes comparten grupo en la partición. El mejor modelo tiene un MAE de 469 USD/m² en la validación cruzada. El detalle está en [docs/modelo.md](docs/modelo.md).

```powershell
python -m entrenamiento.modelo data/raw/<carpeta>/avisos.json --catalogo zonaprop
```

### Comparación de seis modelos

`entrenamiento.comparar_modelos` entrena seis modelos de scikit-learn con la misma partición: regresión lineal, árbol de decisión, random forest, HistGradientBoosting, MLP y ElasticNet. La mediana de comparables queda como referencia. Ganan los ensambles: HistGradientBoosting llega a 469 USD/m² en la validación cruzada, y a 410 al sumar antigüedad y cocheras. Los resultados y su lectura están en [docs/modelo.md](docs/modelo.md#comparación-de-seis-modelos--14-de-noviembre-de-2026).

```powershell
python -m entrenamiento.comparar_modelos --control-inmobiliaria
```

## Datos reales en la app y validación

La base `data/local/real.sqlite3` tiene cargado el catálogo consolidado y el Mapa del Delito de 2025. Al 8 de noviembre de 2026 suma 1.535 avisos, de los que 18 son de Clarín Inmuebles. Para generar alertas reales:
1. Guardá una búsqueda.
2. Corré una captura posterior en una carpeta nueva.
3. Importá su `avisos.json` en **Datos reales**.

Cada ID nuevo que coincida genera una alerta, y reimportar el mismo lote no genera ninguna.

### Actualización automática

La tarea de Windows **PrecioEntornoCABA\Actualizar avisos** corre cada 2 días a las 9:00. Ejecuta [scripts/actualizar.cmd](scripts/actualizar.cmd), que llama a `python -m precio_entorno.actualizar --operacion venta` y después a `--operacion alquiler`, las dos con `--autorizacion-confirmada`. Para cada operación:
- **Captura:** toma los 200 avisos más recientes de cada sitio. En Migliorisi solo pide el detalle de los avisos nuevos. En alquiler también incluye Mob, que lee la página general de Capital Federal y los listados de departamentos por barrio hasta juntar 200 avisos.
- **Importación:** guarda el lote en `data/local/real.sqlite3`, donde se generan las alertas.
- **Historial:** agrega una línea a `data/local/actualizaciones.jsonl` con avisos nuevos y alertas. La salida completa queda en `data/local/actualizar.log`.

Las alertas se ven en la app, en **Datos reales**.

La tarea se crea o se rehace con [scripts/programar-actualizar.ps1](scripts/programar-actualizar.ps1):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\programar-actualizar.ps1
```

Así queda configurada desde el 12/12/2026:
- **Corre sin ventana**, mediante [scripts/sin-ventana.vbs](scripts/sin-ventana.vbs). Con una consola visible, cerrarla cortaba la captura a mitad de camino.
- **Si la computadora estaba apagada a las 9:00, corre apenas se pueda.** Antes esa corrida se perdía: entre el 9/11 y el 11/12 no llegaron a empezar 7 de las 17 corridas previstas.
- **Espera a que haya red** y tiene un tope de 4 horas.

Para administrar la tarea desde PowerShell:

```powershell
schtasks /Query /TN "PrecioEntornoCABA\Actualizar avisos"
```

```powershell
schtasks /Change /TN "PrecioEntornoCABA\Actualizar avisos" /DISABLE
```

```powershell
schtasks /Delete /TN "PrecioEntornoCABA\Actualizar avisos" /F
```

### Alertas por correo con Make

Si `MAKE_WEBHOOK_URL` está en el entorno o en `.env`, cada actualización envía su resumen a ese webhook de Make, haya alertas o no, y también si falló. La URL tiene que ser `https` en un dominio `*.make.com`. Viajan el estado de la corrida (`ok`, `parcial` o `error`), los conteos y las alertas nuevas, sueltas y agrupadas por búsqueda con un resumen listo para el correo. De cada aviso viajan la búsqueda, el ID, el barrio, el precio, la superficie, los ambientes y el enlace, sin datos personales. Si el envío falla, se reintenta una vez y el resultado queda en `actualizaciones.jsonl`, sin detener la actualización. Si la corrida falla, `actualizar.py` termina con código 1.

El escenario **"Precio y Entorno CABA - Alertas"**, que recibía este webhook, quedó inactivo el 9 de noviembre de 2026. Desde entonces, las alertas por correo las orquesta Make con Apify. «Precio y Entorno CABA - Búsquedas» recibe las altas y bajas de la web. «Precio y Entorno CABA - Alertas con Apify» corre cada 2 días el Actor `precio-entorno-alertas` y escribe a cada persona. Los dos escenarios se crean con `python -m precio_entorno.make_escenarios crear` y están descritos en la [arquitectura](docs/arquitectura.md#81-actor-de-alertas). Ambos usan la planilla de Google Sheets "Precio y Entorno CABA - Alertas (venta y alquiler)". La planilla tiene operación, precio, moneda, expensas y los datos del aviso, más `valoracion` y `motivo` para la validación con la inmobiliaria. La primera planilla, "Precio y Entorno CABA - Alertas", quedó sin uso y solo tiene una fila de prueba. Las conexiones de Google se autorizan desde un navegador que permita ventanas emergentes, y la de Gmail vence el 6 de mayo de 2027. Para probar cada ruta con una corrida ficticia, sin capturar ni importar:

```powershell
python -m precio_entorno.actualizar --probar-make alertas
python -m precio_entorno.actualizar --probar-make sin-novedades
python -m precio_entorno.actualizar --probar-make error
```

La tarea corre solo con la sesión de Windows iniciada. Si una inmobiliaria retira el permiso o empieza a bloquear, quitá su sitio con `--sitios` en `scripts/actualizar.cmd` o deshabilitá la tarea. El [protocolo de validación](docs/validacion-inmobiliaria.md) y su [planilla](docs/plantillas/registro-validacion.csv) guían la prueba de dos semanas con una inmobiliaria: tiempo ahorrado, alertas útiles, costo operativo y disposición a pagar.

## Pipeline Analytics con Make, Apify y Looker Studio

Make baja de Google Drive los avisos crudos y se los pasa al Actor `precio-entorno-analytics` de Apify, que hace el ETL. Guarda en Drive el CSV limpio y se lo pasa al mismo Actor para el EDA. Después carga las seis tablas en una planilla de Google, de donde lee el dashboard de Looker Studio. El recorrido, los costos, cómo correrlo en la demo y la guía del dashboard están en [docs/pipeline-analytics.md](docs/pipeline-analytics.md).

### Escenario de Make

La captura del editor está al principio, en [Flujo de datos](#flujo-de-datos-make-orquesta-apify-procesa).

| # | Módulo | Qué hace |
| --- | --- | --- |
| 1 | Google Drive · Download a file | Baja los avisos crudos de `01_crudo` |
| 2 | HTTP · Apify `run-sync` | Actor con `operacion: etl`: devuelve el CSV limpio |
| 3 | Google Drive · Upload a file | Guarda el CSV limpio en `02_limpio` |
| 4 | Google Drive · Download a file | Relee ese CSV, para que el EDA y la inferencia usen lo que quedó en Drive |
| 5 | HTTP · Apify `run-sync` | Actor con `operacion: eda`: devuelve las tablas del dashboard |
| 6 | Google Sheets · Make an API call | `values:batchClear` de las pestañas |
| 7 | Google Sheets · Make an API call | `values:batchUpdate` de las seis tablas del EDA |
| 8 | HTTP · Apify `run-sync` | Actor con `operacion: inferencia`: referencia de publicación de cada aviso con el modelo ya entrenado |
| 9 | Google Sheets · Make an API call | `values:batchUpdate` de la pestaña `predicciones` |

Corrida del 20/11/2026 desde el editor: 9 operaciones en 1 minuto, con éxito. La pestaña `predicciones` quedó con 3.806 referencias, primero las que están más por debajo de su referencia. El dashboard de Looker Studio las muestra en la página «Referencias del modelo», con filtros de lectura y barrio.

![Página del escenario con la corrida del 20/11/2026: Success, 9 operaciones](docs/img/make/escenario-pipeline-analytics-corrida.png)

El escenario se crea o actualiza con `python -m precio_entorno.make_pipeline crear`.

### Código fuente del Actor

El Actor es **solo de inferencia**: usa el modelo ya entrenado y nunca entrena ni itera por lotes. El entrenamiento está en [`entrenamiento/entrenar.py`](entrenamiento/entrenar.py), que no entra al Actor.

| Archivo | Qué hace |
| --- | --- |
| [`actores/analytics/.actor/`](actores/analytics/.actor/) | `actor.json`, `input_schema.json`, `Dockerfile` y `requirements.txt` del Actor |
| [`actores/analytics/main.py`](actores/analytics/main.py) | Solo orquesta (10 sentencias, una función): lee la entrada con el SDK, llama a la etapa y publica lo que devuelve |
| [`src/etapas.py`](actores/analytics/src/etapas.py) | Qué produce cada operación (`etl`, `eda`, `inferencia`): registros, filas del dataset y mensaje de estado |
| [`src/limpieza.py`](actores/analytics/src/limpieza.py) | Avisos crudos + delitos por barrio → CSV limpio sin nulls y reporte de calidad |
| [`src/entrada.py`](actores/analytics/src/entrada.py) | Decodifica la entrada, lee el CSV limpio y lo pasa a las variables del modelo, sin ajustar nada |
| [`src/eda.py`](actores/analytics/src/eda.py) | Tablas del dashboard: resumen, barrios, ambientes, fuentes, distribución y correlaciones |
| [`src/inferencia.py`](actores/analytics/src/inferencia.py) | Carga el modelo (controla SHA-256 y versión de scikit-learn) y estima la referencia de publicación |
| [`src/negocio.py`](actores/analytics/src/negocio.py) | Compara el USD/m² publicado con la referencia, ordena qué revisar primero y arma los cuerpos para Google Sheets |

La entrada `operacion` elige la etapa: `etl`, `eda` o `inferencia`. El archivo entra solo por `contenidoBase64`, con el SDK: el Actor no descarga nada. El modelo entrenado (`src/modelo/`) y el resumen de delitos por barrio (`src/referencias/delitos_barrio.json`) están versionados en la carpeta del Actor: `empaquetar` los publica desde `data/processed/inferencia/` y `data/raw/delitos_2025.csv` después de verificar sus huellas. Las dos rutas están ancladas a `Path(__file__).parent`, se controla que existan y, si faltan, el Actor falla con `FileNotFoundError`. `main.py` solo usa el SDK (`get_input`, `push_data`, `set_value`, `set_status_message`) e importa la lógica. El Actor no importa nada de Lüga salvo el contrato de avisos (`importing.py` y `descripcion.py`), y `tests/test_actor_analytics.py` controla las reglas: datos solo por el SDK, sin entrenamiento, modelo con ruta anclada y `main.py` con a lo sumo 30 sentencias, 3 funciones y un nivel de bucle.

```powershell
python -m precio_entorno.pipeline_analytics etl data/raw/venta-consolidada-20261108/avisos.json
python -m precio_entorno.pipeline_analytics eda data/processed/pipeline/dataset_limpio.csv
python -m precio_entorno.pipeline_analytics inferencia data/processed/pipeline/dataset_limpio.csv
```

Para publicarlo en Apify (cuenta 2), con el modelo y los delitos dentro del Actor:

```powershell
python -m precio_entorno.apify_analytics empaquetar
python -m precio_entorno.apify_analytics subir --account 2
python -m precio_entorno.apify_analytics probar --account 2
```

El Actor también se entrega solo, sin el resto de Lüga, en
[montesquieu891/luga-actor-analytics](https://github.com/montesquieu891/luga-actor-analytics).
Es una copia exacta de lo que se sube a Apify. Para regenerarlo, se exporta sobre un clon de ese
repositorio y se hace commit:

```powershell
python -m precio_entorno.apify_analytics exportar --destino ..\luga-actor-analytics
```

## Radar de tendencias barriales

Capa editorial de la comparación: cuenta las notas inmobiliarias de Clarín, LA NACION y TN centradas en cada barrio y las aperturas de locales que esas notas reportan con fecha. Mide la cobertura de los medios monitoreados, no la demanda inmobiliaria. Está separada de los avisos, los delitos y los datos de ejemplo.

```bash
python -m precio_entorno.radar
```

Toma las notas de los siete días calendario anteriores, guarda cada medio por separado en `data/local/radar/` y muestra el boletín. La interfaz web lo lee de `/api/radar`. La tarea de Windows **PrecioEntornoCABA\Radar de noticias** lo corre los lunes a las 9:00 con [scripts/radar.cmd](scripts/radar.cmd). Fuentes, permisos, reglas de barrios y aperturas, fallas y límites: [docs/radar.md](docs/radar.md).

## Organización

La carpeta por carpeta está en [Estructura del repositorio](#estructura-del-repositorio). La [arquitectura técnica](docs/arquitectura.md) describe en detalle el stack, los módulos y sus dependencias, el esquema de la base con sus relaciones, la captura, Apify, Make, GitHub y los pendientes técnicos.

Las pruebas cubren la importación, las alertas, el pipeline de Analytics y las reglas del Actor:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Lectura con PatternTree

[PatternTree](https://github.com/carcruz97/PatternTree) clasifica cada línea de código por sus imports y estima la complejidad contando bucles anidados. Ninguna función del repositorio tiene un bucle dentro de otro: cuando un recorrido necesita dos niveles, el de adentro es una función propia con nombre. Un resultado necesita aclaración:

- **Llamadas a Apify.** [precio_entorno/apify_client.py](precio_entorno/apify_client.py) es un cliente propio de la API REST de Apify escrito con `urllib` de la librería estándar. PatternTree solo reconoce como SDK + API los paquetes `apify`, `apify_client`, `requests`, `httpx`, `aiohttp` y `fastapi`, así que esas llamadas figuran como lógica. El uso del SDK se ve en [precio_entorno/actor_main.py](precio_entorno/actor_main.py) y [actores/analytics/main.py](actores/analytics/main.py) (`from apify import Actor`), y los endpoints en [precio_entorno/api.py](precio_entorno/api.py).
