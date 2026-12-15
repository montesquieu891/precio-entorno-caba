# Modelo de alquiler

Cifras al 12/12/2026, sobre la base de alquiler: 5.680 avisos de 48 barrios, vistos por primera vez entre el 8/11 y el
7/12/2026. El modelo se reentrenó el 14/12 con 16.684 avisos ajustados (versión `7eaefe17510c49a8`) y el 15/12 sumó las
expensas por m² y si el aviso es amueblado o temporario (versión `3691470ae6611f31`). Las cifras vigentes están en la
[tarjeta](tarjetas/modelo-alquiler.md); lo que cambió, en §4, en «[Reentrenamiento del 14/12](#reentrenamiento-del-14122026)»
y en «[Expensas, amueblado y temporario](#expensas-amueblado-y-temporario-en-el-modelo-15122026)».
Son **alquileres mensuales publicados**, no contratos firmados ni tasaciones. Los delitos registrados no
entran al modelo.

El protocolo es el mismo que el de venta ([`docs/modelo-protocolo-unico.md`](modelo-protocolo-unico.md) y
[`docs/modelo-venta-v2.md`](modelo-venta-v2.md)): CV anidada agrupada 5×3 por bloques de edificio, prueba hacia
adelante con avisos nuevos en el mercado, rango CQR calibrado y la misma lectura conformal con Benjamini–Hochberg.
Este documento cuenta solo lo que cambia en alquiler.

Informes y artefactos:
- [`reports/modelo-alquiler/evaluacion.md`](../reports/modelo-alquiler/evaluacion.md): la evaluación;
- `data/processed/dataset-alquiler/manifiesto.json`: el dataset (fuentes, monedas, reglas de carga);
- `data/processed/inferencia-alquiler/`: el modelo. No va al Actor de Apify ni a Git (tiene coordenadas e ids de
  avisos, y el repositorio es público).

```
python -m entrenamiento.cotizaciones --desde 2026-10-01          # 1. serie oficial del BCRA (una vez, y al ampliar)
python -m entrenamiento.dataset --operacion alquiler             # 2. dataset en ARS/m² por mes
python -m entrenamiento.evaluar --dataset data/processed/dataset-alquiler/dataset_modelo.csv \
    --informe reports/modelo-alquiler --salida data/processed/evaluacion-alquiler
python -m entrenamiento.entrenar entrenar --dataset data/processed/dataset-alquiler/dataset_modelo.csv \
    --evaluacion reports/modelo-alquiler/evaluacion.json \
    --oof data/processed/evaluacion-alquiler/predicciones_oof.csv --salida data/processed/inferencia-alquiler
python -m precio_entorno.valuaciones --operacion alquiler        # 3. lo que lee la web
```

## 1. Moneda: un solo objetivo en pesos

El 81 % de los avisos se publica en pesos (4.605) y el 19 % en dólares (1.075). El objetivo es **ARS por m² cubierto
por mes**.
- **Conversión.** Un aviso en USD se convierte con el tipo de cambio oficial del BCRA (API pública de Estadísticas
  Cambiarias) del día de su primera vista. Un fin de semana o feriado usa el último día hábil anterior, y nunca se
  inventa una cotización hacia atrás. Ningún aviso quedó sin cotización.
- **El original se conserva.** `precio_publicado`, `moneda` y `cotizacion` quedan en el dataset: la conversión es una
  vista derivada, con su fuente y su fecha.
- **La moneda es variable del modelo.** Un alquiler en dólares es otro segmento: se concentra en Palermo, Puerto Madero
  y Recoleta, y se publica más caro por m² aun convertido (mediana en Palermo: 21.394 ARS/m² en pesos contra 30.910 en
  dólares convertidos).
- **Por qué el oficial y no el MEP.** El BCRA no publica el MEP. En una ventana de un mes la brecha casi no se mueve, y
  la variable `moneda` absorbe la diferencia de nivel. Hay que revisarlo cuando los datos cubran varios meses.
- **La moneda de la primera vista.** 13 avisos cambiaron de moneda después de publicarse. Se usa la de la primera
  vista, igual que el precio.

El contrato de entrada (`entrada.validate`) separa las operaciones: un frame con `moneda` (precio en pesos) no entra
al modelo de venta, y uno con `currency` no entra al de alquiler.

## 2. Datos y errores de carga

- **Duplicados.** No hay pares etiquetados de alquiler, y el emparejador se ajustó con pares de venta. Por eso los
  grupos salen de la regla anterior (`duplicate_groups`) más los bloques de edificio: 4.487 grupos.
- **Errores de carga.** Las reglas son las de venta, con un mínimo de **ARS 100.000 por mes** en lugar de USD 25.000.
  Quedan 78 avisos fuera del ajuste: 37 con la cubierta menor a la mitad de la total, 27 con superficie imposible para
  su barrio, 13 con menos de 12 m² por ambiente y 2 bajo el mínimo. Se miden igual.
- **Ajuste del contrato.** El indicador `ajuste_frecuente` (mensual, bimestral o trimestral) se lee desde el
  12/12/2026, sin guardar el texto. Los avisos anteriores no lo tienen, así que todavía no es variable. Entra como
  candidata cuando haya cobertura.
- **Sin deflactar.** Con un mes de datos, deflactar por IPC agrega ruido. Ver la deriva en §4.

## 3. Resultados: CV anidada agrupada

| Modelo | MAE (ARS/m² por mes) | IC 95 % | MdAPE | ±20 % | ΔMAE contra comparables |
|---|---|---|---|---|---|
| Mediana de comparables | 4.562,9 | 4.368–4.745 | 15,8 % | 61 % | — |
| Ridge (log) | 3.709,7 | 3.560–3.854 | 12,5 % | 70 % | −853 [−958; −758] |
| HGB (objetivo crudo, pérdida absoluta) | 3.503,4 | 3.348–3.646 | 11,7 % | 73 % | −1.060 [−1.152; −967] |
| HGB (log) | 3.490,8 | 3.344–3.627 | 11,5 % | 73 % | −1.072 [−1.174; −966] |
| LightGBM (log) · solo evaluado | 3.486,9 | 3.337–3.624 | 11,7 % | 74 % | −1.076 [−1.190; −969] |
| **Procedimiento publicado** | **3.493,9** | **3.341–3.642** | **11,6 %** | **73 %** | **−1.069 [−1.165; −973]** |

En los informes, la familia de objetivo crudo se llama «HGB (USD/m², pérdida absoluta)». El nombre viene de venta y es
la clave de los informes publicados. En alquiler esa familia predice ARS/m².

- La búsqueda interna eligió el HGB de objetivo crudo en 4 pliegues y el HGB (log) en 1. El reajuste final con todos los
  datos eligió HGB (log). LightGBM no gana, igual que en venta.
- **Qué aporta cada grupo de variables:** solo los campos básicos dan 3.797,9; con el entorno, 3.689,0; con todo
  (vecinos, edificio, rasgos, calidad del pin, moneda), 3.493,9.
- **Dónde erra más:** Puerto Madero (MAE 11.177, MdAPE 18 %), Palermo (5.934) y Retiro (5.299), donde se mezclan los dos
  segmentos de moneda. Los barrios del oeste y del sur erran entre 1.700 y 2.600 (MdAPE 7–11 %).
- **Sensibilidad espacial:** con pliegues por celda de ~1 km el MAE sube 74 ARS/m². El optimismo por cercanía es chico.

## 4. Prueba hacia adelante y deriva

Entrena con 4.384 avisos vistos antes del 7/12 y prueba con 321 avisos nuevos en el mercado desde esa fecha.

- Procedimiento: MAE 4.078,8 [3.526; 4.727]. Comparables: 5.251,1. **ΔMAE −1.172 [−1.541; −814]**: el modelo gana con
  significancia también en avisos que nunca vio.
- **Sesgo mediano +670 ARS/m²** (~3 %): los avisos nuevos se publican por encima de lo que espera un modelo ajustado con
  avisos de semanas anteriores. Es lo esperable con alquileres en pesos e inflación mensual.
- Los dos remedios de venta no entran. Los pesos por recencia empeoran: +103 [−65; 285]. La corrección por el sesgo
  reciente no cambia nada: −1,1 [−2,1; 0,0]. El sesgo de la ventana interna anterior al corte era nulo, y la deriva
  apareció después.
- **Pendiente:** con varios meses de datos, evaluar el objetivo deflactado por IPC, o una tendencia temporal, con la
  misma prueba hacia adelante.

**Actualización del 14/12/2026: con los avisos nuevos de Zonaprop.** Los 321 avisos «nuevos» de arriba incluían stock
viejo mal marcado (corregido el 13/12), y ninguno de Zonaprop. Con las lecturas de recientes del 18/11 y del 6 y 7 de
diciembre contadas como avisos nuevos ([datos](datos.md)), la prueba entrena con 4.248 avisos vistos antes del 29/11 y
mide con 974 avisos nuevos:

- Procedimiento: MAE 3.590,1 [3.261,1; 4.001,3]. Comparables: 4.704,1. **ΔMAE −1.114 [−1.333; −911].** Sesgo mediano −68.
- Por fuente: Zonaprop (803) 3.535 y sesgo −120; Century21 (89) 4.071; Mob (82) 3.606 y sesgo +576.
- Rango P10–P90: 11,4 % por debajo y 10,9 % por encima.
- **La alerta no estaba calibrada:** el 6,9 % [5,5 %; 8,6 %] de los avisos nuevos tenía p < 0,05, contra el 5 %
  prometido. Con 53 avisos esto no se veía. Se corrigió el mismo día (ver abajo).

**Corrección de la alerta (14/12/2026).** Dos causas:

1. **La prueba no medía lo mismo que el servicio.** Contaba los probables errores de carga, que el servicio nunca alerta,
   y usaba solo los residuos globales, cuando el modelo publicado calibra por fuente. Midiendo lo mismo que el servicio,
   la calibración de siempre (`cv`, residuos fuera de pliegue) da 6,4 % [5,0; 8,1] con p < 0,05 y 11,5 % [9,7; 13,7]
   con p < 0,10.
2. **Los avisos nuevos se dispersan más que los residuos de la CV.** El percentil 5 del residuo log es −0,34 en los
   avisos nuevos y −0,31 en la CV. Calibrar por moneda o por fuente no lo arregla: en pesos, la cola de la CV es todavía
   más angosta.

El remedio es calibrar con avisos del mismo tipo que los que alerta el servicio. La calibración `reciente` usa los
residuos en los avisos nuevos de la validación temporal interna (774 antes del corte): da **5,6 % [4,3; 7,2] con
p < 0,05 y 8,5 % [6,9; 10,4] con p < 0,10**. La prueba hacia adelante elige entre `cv` y `reciente` igual que con el
rango: la que menos se pasa de lo prometido en el peor umbral, y `cv` si ninguna se pasa. En alquiler gana `reciente`;
en venta sigue `cv` (4,5 % y 8,6 %), porque `reciente` sería conservadora de más (3,1 % y 5,8 %). La elección mira la
misma prueba que informa la tasa, así que la cifra de `reciente` es algo optimista. La próxima prueba con avisos
posteriores la confirma o no. El artefacto guarda la calibración elegida (`calibracion` y `report.alerta`), y el ciclo
la aplica igual en la compuerta del retador.

## 5. Rango P10–P90 y lectura

- **Rango.** Con la calibración `cv`, cada cola quedó dentro de ±5 puntos de lo nominal en avisos nuevos. Por debajo
  queda el 7,5 % [5,1; 10,9] y por encima el 6,9 % [4,6; 10,2], así que el rango es algo conservador. El ancho relativo
  mediano es 56 %. Se muestra para unidades sueltas y avisos sin pin exacto. En los emprendimientos la cola superior
  cubrió de más (2,3 %), así que se muestra solo la estimación.
- **Lectura conformal.** En avisos nuevos, el 13,7 % [10,4; 17,9] tiene p < 0,10 (se esperaba 10 %): la alerta daría
  algo más de falsas gangas que las prometidas. Eso viene de la deriva de §4. Con Benjamini–Hochberg por barrio, la
  corrida del 12/12 no marca ningún aviso como «debajo de lo esperado».

## 6. Valuaciones en la web (`data/processed/valuaciones/alquiler.json`)

- **Cada aviso se muestra en su moneda.** Un aviso en USD se compara en pesos con la última cotización oficial guardada
  (11/12/2026: ARS 1.629). Su estimación y su rango vuelven a USD con esa misma cotización. El archivo y la web dicen qué
  cotización se usó.
- **Redondeo según la escala:** miles de pesos y decenas de dólares.
- **Índice por barrio en ARS/m² por mes**, para la misma unidad estándar de venta, publicada en pesos. Se calcula solo
  sobre las ubicaciones de los avisos en pesos de cada barrio. Ejemplo: Puerto Madero tiene 171 alquileres, pero solo
  6 en pesos. Evaluar la unidad en pesos en las 171 ubicaciones sería una extrapolación del modelo con un IC angosto de
  mentira. Con 6 puntos, la varianza es grande y el barrio se contrae hacia la media de CABA. La web muestra el índice
  solo en búsquedas en pesos.
- **El índice de alquiler en pesos es plano, y es lo que muestran los datos.** Un 2 ambientes de 40–60 m² se publica en
  una mediana de 17.442 ARS/m² en Villa Lugano y 20.783 en Palermo: una diferencia del 19 %, contra el 2× que hay en
  venta. El índice queda por debajo de esas medianas porque la unidad estándar no declara rasgos (balcón, amenities) y
  tiene la antigüedad mediana.

### Reentrenamiento del 14/12/2026

Los informes miden con MAE. El R² sale de las predicciones fuera de pliegue (`predicciones_oof.csv`, HGB log, sin
errores de carga) del modelo anterior y del nuevo:

| | Modelo `bf5b96add3a63e56` (12/12) | Modelo `7eaefe17510c49a8` (14/12) |
|---|---|---|
| Avisos | 5.602 | 16.684 |
| R² en ARS/m² (escala log) | 0,547 (0,577) | 0,658 (0,683) |
| Mismos 5.600 avisos: R² (escala log) | 0,547 (0,576) | 0,607 (0,604) |
| Mismos 5.600 avisos: MAE | 3.407,6 | 3.283,5 |

La comparación justa es la de los mismos avisos: unos 6 puntos de R² y 124 ARS/m² menos de error, por entrenar con el
triple de avisos. En la muestra completa el salto parece mayor porque la muestra nueva tiene más dispersión (desvío de
11.064 ARS/m² contra 8.076), y con más dispersión el R² sube aunque el error no baje. Con todos los avisos, errores de
carga incluidos, el R² es 0,648 (venta: 0,741). La mediana de comparables explica 0,347 en alquiler y 0,391 en venta:
el alquiler es más difícil de predecir con estos datos, aunque el error relativo es casi el mismo (MdAPE 11,5 % y
11,3 %).

### Amueblados y temporarios (15/12/2026)

Hipótesis: el R² de alquiler queda debajo del de venta porque el precio depende de cosas que los avisos no traen
ordenadas, como si está amueblado o si es un alquiler temporario. Las capturas no guardan la descripción, pero en
Zonaprop la URL trae el título del aviso. Se buscó en el título «amoblado/amueblado» (sin «sin amoblar») y
«temporario/temporal/por día/corto plazo», y se cruzó con el error fuera de pliegue del modelo publicado. Cubre 14.691
de los 16.684 avisos (88 %); no se guardaron títulos.

| Grupo | Avisos | % | % en USD | Residuo mediano | MdAPE | Parte del error cuadrático |
|---|---|---|---|---|---|---|
| Amueblado | 950 | 6,5 % | 56 % | +10 % (pesos +11 %, dólares +5 %) | 15,6 % | 12,3 % |
| Temporario | 170 | 1,2 % | 84 % | +5 % | 13,6 % | 3,4 % |
| Ninguno | 13.571 | 92,4 % | 19 % | −1 % | 11,0 % | 84,3 % |

- **El efecto existe:** los amueblados se publican alrededor de un 10 % más caros que la estimación.
- **No explica el R²:** sin estos avisos, el R² de Zonaprop pasa de 0,668 a 0,664. Una corrección por marca y moneda,
  ajustada fuera de pliegue por grupo de duplicados, lo lleva a 0,672: +0,004 [0,001; 0,006] por bootstrap de grupos.
  El MAE baja de 3.841 a 3.810 ARS/m². Sola, como corrección posterior, aporta poco; como variable del modelo,
  junto con las expensas, pasa la regla (sección siguiente).
- **No genera falsas gangas:** quedan subestimados, o sea que parecen caros; la alerta mira la cola de abajo.
- **Límites:** solo el título (un aviso que lo dice en la descripción queda sin marcar, así que el efecto puede ser algo
  mayor); las inmobiliarias no tienen título en la URL; no se midió si las expensas están incluidas en el precio.

### Expensas, amueblado y temporario en el modelo (15/12/2026)

**Diagnóstico.** Con el modelo del 14/12, los avisos en dólares (23 %) cargaban el 77 % del error cuadrático, el 10 % más
caro el 62 % y Puerto Madero el 34 %. Sacando el 1 % de avisos con más error, el R² pasaba de 0,658 a 0,707: el R² en
pesos lo dominan los alquileres de lujo y temporarios. El 85 % de los avisos trae expensas, que el modelo no usaba.

**Prueba previa** (mismos 5 pliegues externos, HGB log con parámetros fijos, ΔR² con IC por bootstrap de grupos):

| Variante | R² | ΔR² [IC 95 %] |
|---|---|---|
| Modelo del 14/12 | 0,658 | — |
| + expensas por m² | 0,680 | +0,022 [0,013; 0,032] |
| + amueblado y temporario (título) | 0,664 | +0,006 [0,002; 0,010] |
| + precio de vecinos y del edificio | 0,664 | +0,005 [−0,012; 0,022] |
| Un modelo por moneda | 0,655 | −0,003 [−0,013; 0,005] |

**Cambios.**
- `contrato.TRAITS` suma `furnished` (amueblado) y `short_term` (temporario). Cada captura los lee del título y la
  descripción, sin guardar el texto. Son solo de alquiler (`RENT_MODEL_FIELDS`, fuera de `PRICE_FIELDS`).
- Los avisos guardados de Zonaprop se completaron desde el título de la URL con
  `python -m precio_entorno.rasgos_titulo --operacion alquiler`: 14.845 avisos, 1.015 amueblados y 169 temporarios.
  Las inmobiliarias anteriores quedan sin dato (el HGB lo trata como faltante).
- `expensas_m2` = expensas / m² cubiertos, calculada al vuelo (`entrada.DERIVED`).
- La unidad estándar del índice por barrio pasa a ser sin amueblar, no temporaria y con las expensas por m² medianas.

**Resultado con el protocolo completo** (CV anidada 5×3, prueba hacia adelante desde el 29/11, 1.000 remuestreos):

| | Modelo `7eaefe17510c49a8` | Modelo `3691470ae6611f31` |
|---|---|---|
| MAE CV (ARS/m²) | 3.909,7 [3.769,6–4.068,2] | 3.795,8 [3.668,7–3.940,8] |
| MdAPE CV | 11,5 % | 11,3 % |
| R² CV (sin errores de carga; escala log) | 0,648 (0,658; 0,683) | 0,666 (0,677; 0,699) |
| MAE en avisos nuevos (974) | 3.590,1 | 3.571,6 |
| Alerta: p < 0,05 en avisos nuevos (`reciente`) | 5,6 % [4,3–7,2] | 5,6 % [4,3–7,2] |
| Rango: fuera por debajo / por encima | 11,4 % / 10,9 % | 12,9 % / 10,5 % |

- Sobre los mismos avisos y pliegues: ΔMAE −113,8 [−150,1; −79,6] y ΔR² +0,018 [0,010; 0,026]. La ganancia es menor
  que en la prueba previa (+0,028 con todo junto) porque aquella sumaba también los vecinos.
- Ablación (`reports/modelo-alquiler/ablacion.json`): quitar `expensas_m2` sube el MAE 72,7 [40,8; 102,5]; quitar
  amueblado y temporario, 34,0 [19,5; 49,2]. Las dos pasan la regla del intervalo.
- En avisos nuevos el MAE casi no cambia, y el sesgo mediano pasa de −68,2 a +102,2 ARS/m² (de subestimar a
  sobrestimar, los dos chicos frente a un precio de ~20.000).
- El rango queda algo corto por debajo (12,9 % [11,0–15,2] fuera, contra el 10 % nominal), dentro de la tolerancia de
  ±5 puntos. La compuerta lo sigue mirando en cada ciclo.
- La misma ablación muestra que, en alquiler, `unidades_mismo_edificio` (−14,5 [−37,6; 7,1]) y el entorno
  (−14,7 [−37,0; 7,4]) ya no aportan con intervalo que excluya el 0. No se quitan: el conjunto sigue congelado y
  sacarlas por esta corrida sería ajustar a la CV.

## 7. Limitaciones

- Un mes de datos, con una deriva de precios en pesos que el modelo todavía no corrige (§4).
- El MEP no está disponible en el BCRA. Con brechas que se mueven, la conversión al oficial puede sesgar el segmento en
  dólares.
- No hay pares de duplicados etiquetados en alquiler.
- El modelo no va al Actor de Apify. Alquiler no pasa por Sheets ni por Looker: solo lo usan la web y
  `actualizar --operacion alquiler --inferencia`.

**Operación continua (D4).** La tarea programada actualiza la serie del BCRA, valúa los alquileres vigentes y corre
`entrenamiento.ciclo --operacion alquiler`, con la misma compuerta y los mismos monitores que venta (ver
[`docs/modelo-protocolo-unico.md`](modelo-protocolo-unico.md) §5.1). El sesgo se juzga en relación con el precio
(5 %), así que los +670 ARS/m² de hoy (~3,5 %) no disparan un aviso.
