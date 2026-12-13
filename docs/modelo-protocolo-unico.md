# Modelo de precios publicados · protocolo único y ciclo de reentrenamiento

Responde la devolución de Ciencia de Datos del 3/12/2026 (4,0/5; Feature Engineering y Business Value en 3). Cifras al
10/12/2026, sobre la base de venta: 7.834 avisos en USD (7.400 inmuebles, 48 barrios). Son **precios de publicación**,
no tasaciones ni precios de cierre. Los delitos registrados no entran al modelo: se muestran como contexto, con su
período y su unidad geográfica.

> **Actualización 11/12/2026:** el modelo vigente es la v2 ([`docs/modelo-venta-v2.md`](modelo-venta-v2.md)), con
> partición por edificio, rango de precio y dos variables nuevas. Este documento conserva las cifras de la v1.

Informes que respaldan este documento:
- [`reports/modelo/evaluacion.md`](../reports/modelo/evaluacion.md): el protocolo único.
- [`reports/modelo/ablacion.json`](../reports/modelo/ablacion.json): la ablación.
- [`docs/diccionario-modelo.md`](diccionario-modelo.md): el diccionario.

| Pedido de la devolución | Dónde se responde |
|---|---|
| Un solo MAE por modelo, con el mismo protocolo | §2 (comparación con el modelo anterior en §2.4) |
| MAE por fuente y con campos completos contra básicos | §2.2 |
| Qué error es peor para la alerta, y medirlo | §1 y §4 |
| Diccionario con «por qué la uso»; ¿lat, lon y barrio repiten lo mismo? | diccionario y §3 |
| Decisión explícita sobre outliers | §1.3 |
| Definir el cliente | §1.1 |
| Medir el ahorro de tiempo con entrevistas | §6 (pendiente, a cargo del equipo) |

## 1. Decisiones

### 1.1 Cliente
El cliente es **la persona que busca vivienda**: arma su búsqueda y recibe la alerta. La inmobiliaria valida las
referencias (`docs/validacion-inmobiliaria.md`), pero no es quien paga. Esto coincide con el flujo del producto
(preferencias → barrios → búsqueda guardada → alerta) y con los precios de la primera tanda.

### 1.2 Qué error es peor
La **falsa ganga**: avisarle a alguien que un aviso está por debajo de lo que se publica para inmuebles parecidos
cuando no lo está. Cuesta la confianza en la alerta y tiempo de la persona. Una ganga perdida cuesta menos, porque el
aviso sigue apareciendo en la búsqueda. Por eso la alerta controla la **tasa de falsas gangas** (§4) y acepta perder
algunas.

### 1.3 Outliers
Hay dos niveles, decididos de antemano:
1. **Rangos plausibles** (`precio_entorno/contrato.py`): USD/m² entre 200 y 20.000, y cubierta entre 10 y 2.000 m². Lo
   que queda afuera no entra a la base.
2. **Probables errores de carga** (`entrenamiento/dataset.py`, `load_error_flags`). Salen del **ajuste**, pero no de la
   **medición**: el MAE se informa con y sin ellos. Son 242 avisos (3,1 %):

| Regla | Avisos |
|---|---|
| cubierta < 50 % de la total | 159 |
| precio < USD 25.000 | 59 |
| cubierta > 2,5 veces la mediana de su barrio y ambientes | 16 |
| menos de 12 m² cubiertos por ambiente | 10 |

   Las reglas no dependen del precio por m² del propio barrio. «USD/m² en el 1 % más bajo del barrio» (92 avisos)
   queda **solo como marca para revisar**. Sacarlo del entrenamiento recortaría por el objetivo, justo los avisos
   baratos que la alerta tiene que encontrar, y sesgaría el modelo hacia arriba.

La pérdida tampoco depende de los extremos: el modelo elegido trabaja en logaritmo (un error del 10 % pesa lo mismo
en un monoambiente que en un piso caro) y la métrica es el MAE, no el RMSE.

## 2. Protocolo único (`python -m entrenamiento.evaluar`)

Antes había dos números para el «mismo» modelo:
- **402,6**, del benchmark: CV anidada, objetivo log y 10 variables. Era la mejor de 10 combinaciones, elegida
  sobre las mismas predicciones fuera de pliegue.
- **442,7**, del operativo: una sola partición 80/20, objetivo crudo y 21 variables.

No medían lo mismo, y ninguno describía el artefacto publicado, que se reajusta con todos los datos.

Ahora hay un solo protocolo:
- **CV anidada agrupada 5×3.** Los grupos son el inmueble, con sus copias entre fuentes. Adentro se eligen los
  hiperparámetros de cada familia **y también la familia**. El MAE externo mide el *procedimiento* completo, que es
  exactamente lo que se publica tras reajustar con todo.
- **Candidatos fijados de antemano:** mediana de comparables (referencia), Ridge (log), HGB con pérdida absoluta y HGB
  (log).
- **IC del 95 %** por bootstrap de inmuebles; las comparaciones son apareadas sobre las mismas filas.

### 2.1 Resultado

| Modelo | MAE (USD/m²) | IC 95 % | Sin errores de carga | MdAPE | Dentro de ±20 % | ΔMAE contra comparables |
|---|---|---|---|---|---|---|
| Mediana de comparables (referencia) | 626,3 | 610,2–642,8 | 605,4 | 18,0 % | 55 % | — |
| Ridge (log) | 508,0 | 495,5–521,9 | 492,1 | 14,7 % | 64 % | −118,4 [−129,4; −107,9] |
| HGB, pérdida absoluta | 403,0 | 392,3–415,1 | 386,4 | 10,7 % | 74 % | −223,3 [−234,4; −212,4] |
| **HGB (log) = procedimiento publicado** | **379,5** | **370,0–390,3** | **364,9** | **10,7 %** | **76 %** | **−246,8 [−259,7; −233,9]** |

La búsqueda interna eligió HGB (log) en los 5 pliegues, así que el procedimiento es estable. Ese MAE de **379,5** es
el número único del modelo y reemplaza a 402,6 y a 442,7. La mejora frente a la mediana de comparables es del 39 %.

### 2.2 Cortes que pidió la devolución

| Corte | n | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|---|
| Zonaprop | 3.358 | 339,0 | 324,2–354,1 | −14,6 |
| Migliorisi | 424 | 345,8 | 316,4–375,2 | −15,7 |
| RE/MAX | 917 | 397,3 | 373,3–424,8 | +32,8 |
| Century 21 | 3.117 | 418,6 | 403,4–434,6 | −16,9 |
| Con antigüedad informada | 5.450 | 357,2 | 346,3–368,5 | −6,5 |
| Sin antigüedad | 2.384 | 430,4 | 411,2–452,2 | −23,5 |

**Campos completos contra básicos.** Se mide el mismo modelo en cada pliegue de prueba, vaciando las variables que un
aviso no trae:

| Qué trae el aviso | MAE | IC 95 % |
|---|---|---|
| Todo (estructura, ubicación, entorno, edificio, rasgos) | 379,5 | 370,0–390,3 |
| Básicos + entorno calculado desde el pin | 501,4 | 489,5–514,0 |
| Solo básicos (superficies, ambientes, barrio, pin) | 561,4 | 547,0–576,1 |

Antigüedad, cocheras y rasgos de la descripción valen unos 120 USD/m² de error. Por eso el Actor ahora calcula el
entorno desde el pin con los puntos guardados en el artefacto: antes llegaba vacío y el modelo en servicio rendía como
«solo básicos» (M1 de la auditoría).

Los cortes por barrio y por tercil están en `reports/modelo/evaluacion.md`. El tercil se corta por la **estimación**,
no por el precio observado: cortar por el objetivo fabrica regresión a la media.

### 2.3 Prueba hacia adelante y sensibilidad espacial

**Hacia adelante.** El modelo entrena con 4.360 avisos vistos antes del 29/11 y se prueba con 267 avisos nuevos en el
mercado publicados desde esa fecha, sin ids ni copias vistas antes:

| | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|
| Procedimiento | 687,5 | 602,6–781,8 | −232,3 |
| Comparables | 772,6 | | |
| ΔMAE | −85,1 | −146,7; −20,3 | |

El modelo sigue ganándole a la referencia con significancia, pero en avisos nuevos el error casi duplica al de la CV y
**subestima**: los avisos que entran al mercado se publican más caros que el stock con el que se entrenó. Es la razón
de ser del ciclo (§5). Es la cifra que hay que comunicar como «error esperable en un aviso nuevo».

**Sensibilidad espacial.** Con la misma configuración, el MAE pasa de 379,2 (pliegues por inmueble) a 493,6 (pliegues
por celdas de ~1 km). Hay 114 USD/m² de optimismo por tener vecinos parecidos en el entrenamiento. En el uso real casi
siempre los hay, así que el número por inmueble es el pertinente. El espacial es la cota pesimista para una zona
sin avisos.

### 2.4 ¿Mejor o peor que el modelo anterior?

**Mejor, pero menos de lo que sugiere pasar de 402,6 a 379,5.** Esos números no se pueden restar: salen de datos
distintos (capturas del 7 al 9/11 contra 7.834 avisos de la base, con más fuentes) y de protocolos distintos (una
elección entre 10 combinaciones sobre las mismas predicciones, o una sola partición 80/20).

La única comparación justa es poner los dos modelos a predecir **los mismos avisos nuevos** (§5, primer ciclo):

| | MAE en 368 avisos nuevos |
|---|---|
| Modelo publicado (`1d4013af`, 18/11) | 623,8 |
| Modelo nuevo (procedimiento de este documento) | 598,5 |
| ΔMAE | −25,3 [−58,3; 8,1] |

Se equivoca un 4 % menos, pero el IC incluye el 0. Es **igual o un poco mejor**, no mejor con significancia.

Contra la referencia gana claro en las dos mediciones: 379,5 contra 626,3 en CV y 687,5 contra 772,6 en avisos nuevos
(§2.1 y §2.3).

Lo que cambia de verdad es que el número ahora describe lo que se usa:
- **En servicio, el modelo anterior empataba con la referencia:** MAE 616 contra 627 (M1 de
  `docs/auditoria-integral.md`). Le llegaban vacías variables que había usado al entrenar. El nuevo calcula las mismas
  variables en los dos lados.
- **En avisos nuevos el error es mucho más alto que en CV,** y eso ya pasaba antes: la validación temporal del modelo
  anterior daba 528,7 contra 442,7 (`docs/entrega-inferencia.md`). Ahora queda medido en el protocolo, con su sesgo
  (−232 USD/m²), en lugar de aparecer en un anexo.

## 3. Ablación y variables (`python -m entrenamiento.ablacion`)

Se quita cada grupo y se mide el ΔMAE apareado (fuera de pliegue, IC 95 % por inmuebles). La familia y los
parámetros quedan fijos: son los elegidos por la CV anidada. Un grupo «aporta» si su IC excluye el 0.

| Grupo quitado | ΔMAE | IC 95 % | Decisión |
|---|---|---|---|
| Barrio | +12,4 | 7,5; 17,7 | queda |
| Latitud y longitud | +5,7 | 3,0; 8,6 | queda |
| **Barrio + lat/lon juntos** | **+82,5** | 75,0; 89,9 | — |
| Entorno (5 distancias y conteos) | +13,0 | 9,6; 16,5 | queda |
| Superficie total y ratio | +31,8 | 26,0; 36,9 | queda |
| Ratio cubierta/total | +7,5 | 3,6; 11,3 | queda |
| Edificio (antigüedad, cocheras) | +35,5 | 30,5; 40,7 | queda |
| Rasgos de la descripción | +8,3 | 4,8; 12,0 | queda |

**¿Lat, lon y barrio repiten lo mismo?** En buena parte sí. Por separado, cada uno aporta poco (+12 y +6), porque el
otro lo sustituye. Juntos aportan +82. Los dos se quedan, porque cada uno tiene un aporte propio significativo, y el
barrio cubre el 6 % de avisos sin pin. La importancia por permutación de grupo (permutando juntos lat, lon y barrio)
está en el informe.

**Variables candidatas.** Entran solo si su ΔMAE excluye el 0:

| Candidata | ΔMAE al agregarla | IC 95 % | Decisión |
|---|---|---|---|
| `ratio_cubierta` (cubierta/total) | −8,5 | −12,6; −4,5 | **entró** |
| Fuente del aviso (`agency`) | −0,8 | −2,8; 1,1 | **salió** (antes estaba) |
| m² por ambiente | −2,3 | −4,8; 0,2 | no entra |
| Aviso nuevo en el mercado | −0,6 | −2,0; 0,9 | no entra; no corrige el sesgo hacia adelante |

La fuente salió con la misma regla: no mejora el error, y quitarla hace que el modelo no dependa de quién publica. Los
errores por fuente se siguen informando (§2.2). Como la elección de variables usó las mismas predicciones fuera de
pliegue, el 379,5 puede tener un optimismo menor. La prueba hacia adelante, que no se usó para elegir, es el control.

## 4. Alerta contra falsas gangas

Antes la regla era fija: «≥ 20 % debajo de la referencia». Con muchos avisos por corrida, un umbral fijo da falsas
alarmas en proporción al volumen y no dice cuántas. Ahora un aviso queda «debajo de la referencia» solo si cumple dos
condiciones:
1. está al menos 20 % por debajo (relevancia práctica);
2. su **p-valor conformal** sobrevive a **Benjamini–Hochberg** en la tanda, con FDR ≤ 10 %.

El p-valor es la proporción de avisos «normales» (residuos log fuera de pliegue del entrenamiento, por fuente si hay
≥ 200) que quedaron igual o más abajo que el aviso. Bajo intercambiabilidad es válido. BH garantiza que, de cada 10
avisos marcados, se espera a lo sumo 1 que no sea una anomalía de precio. Los residuos viajan dentro del artefacto, y
el Actor no ajusta nada.

**Medición sobre avisos nuevos.** Si la calibración se sostiene, alrededor del 5 % de los avisos nuevos debería tener
p ≤ 0,05, y alrededor del 10 %, p ≤ 0,10. Resultado: en los 267 avisos nuevos posteriores al 29/11, el 4,5 % [2,6–7,7 %] tuvo p ≤ 0,05 y el 9,0 % [6,1–13,0 %], p ≤ 0,10. La calibración se sostiene aun con la deriva: el sesgo hace que los avisos nuevos queden *más arriba*, y eso vuelve la alerta conservadora, no laxa.

**Límite honesto.** Esto controla «precio anómalo dado lo observable», no «ganga real». Un aviso puede estar barato
por un defecto que el texto no dice. La precisión real se mide con la muestra que revisa la inmobiliaria
(`docs/validacion-inmobiliaria.md`, IC de Wilson). Un proxy de mercado es si los avisos marcados se dan de baja antes.

## 5. Ciclo de reentrenamiento (`python -m entrenamiento.ciclo`)

¿Es correcto sumar muestra con cada tirada? **Sí, con condiciones.** Sin ellas, más datos pueden empeorar el modelo:

| Riesgo | Regla del ciclo |
|---|---|
| Un aviso visto en muchas tiradas pesa más | Una fila por aviso; las copias entre fuentes comparten grupo |
| Sesgo de supervivencia: lo que sigue publicado está caro | Precio de la **primera vista** |
| Stock viejo que parece nuevo (barrido del 7/12: +2.110 avisos viejos) | `origen_captura`: solo los incrementales son «nuevos en el mercado» |
| Mezclar mercados de momentos distintos | Ventana móvil de 180 días |
| Publicar un modelo peor | Compuerta campeón/retador sobre avisos nuevos posteriores al corte |

**Compuerta.** El candidato tiene que cumplir cuatro condiciones:
1. un ΔMAE contra el campeón con un IC 95 % que excluye el 0;
2. ninguna fuente con ≥ 30 avisos empeora más del 10 %;
3. la alerta no es anticonservadora;
4. cada cola de su rango P10–P90 queda dentro de ±5 puntos de lo nominal en los avisos nuevos (desde D4).

Si las cumple, se reevalúa con el protocolo único, se reajusta y queda en `data/processed/inferencia/candidatos/`
(alquiler: `data/processed/inferencia-alquiler/candidatos/`). **Publicar es manual:** en venta,
`python -m precio_entorno.apify_analytics empaquetar --candidato <versión>` y después `subir`; en alquiler, copiar el
candidato a `data/processed/inferencia-alquiler/` y regenerar `valuaciones --operacion alquiler`.

### 5.1 Operación continua (D4)

**Dos modelos, un ciclo.** `python -m entrenamiento.ciclo --operacion {venta,alquiler}`. Los dos usan
`dataset.assemble`, el mismo armado que el entrenamiento: contrato de datos, emparejador de duplicados y, en alquiler,
la serie del BCRA. Antes, el ciclo armaba el dataset sin las formas de los barrios ni el emparejador, así que el
retador se medía sobre otro dataset que el campeón. Cada operación tiene su línea en `data/local/modelos.jsonl` (campo
`operacion`; las líneas anteriores son de venta) y su estado: `ciclo.json` en venta y `ciclo-alquiler.json` en alquiler.

**Qué cuenta como nuevo.** Solo entrena con ≥ 300 avisos aptos posteriores al último ciclo que **el campeón no usó para
ajustarse**. Un modelo recién entrenado con todos los datos no tiene contra qué medirse. Los errores de carga no cuentan:
el campeón los dejó afuera a propósito. Si la ventana de prueba tiene menos de 30 avisos nuevos, el estado es
`pocos_nuevos`: hay que esperar más capturas, no es una falla.

**Tarea programada** (`scripts/actualizar.cmd`), en este orden:
1. captura de venta e inferencia;
2. ciclo de venta;
3. actualización de la serie del BCRA;
4. captura de alquiler e inferencia, si existe el modelo;
5. ciclo de alquiler;
6. `salud --avisar`.

**La serie del BCRA no se arrastra.** Un día sin cotización usa el último día hábil, hasta 5 días antes. Más allá, el
aviso queda sin cotización y se cuenta en `sin_cotizacion`, que es una regla más del monitor de calidad. La valuación
de la web falla con un mensaje claro si la última cotización tiene más de 5 días.

**Monitores** (los calcula el ciclo, que tiene el dataset; `precio_entorno.salud` los lee y avisa al equipo):

| Monitor | Se avisa si |
|---|---|
| Falla del ciclo | estado `error`, incluido un dataset que no cumple el contrato de datos (antes cortaba el ciclo sin registrarlo) |
| Candidato | hay uno aprobado y sin publicar |
| Sesgo del modelo publicado | mediana de (estimación − precio) en avisos nuevos mayor al 5 % del precio por m² mediano. En las líneas viejas, sin el dato relativo: 150 USD/m² en venta |
| Deriva | PSI > 0,25 en precio, superficie, antigüedad, latitud o longitud |
| Cobertura del rango publicado | una cola fuera de 10 % ± 5 puntos, con un IC de Wilson que lo confirma |
| Calidad de datos | una regla (errores de carga, pin fuera del barrio, pin impreciso o compartido, sin cotización) sube más de 2 puntos desde el ciclo anterior de la operación |
| Emparejador de duplicados (venta) | con ≥ 10 pares marcados en etiquetas de personas posteriores a su ajuste, el IC de Wilson de la precisión queda entero por debajo de 0,95 |
| Alertas por corrida | una corrida trae al menos 20 alertas y más de 5 veces la mediana de las 8 corridas anteriores de la operación |

La deriva, el sesgo y la cobertura se juzgan solo si el campeón del ciclo es el modelo publicado. La calidad de datos y
el emparejador se juzgan siempre.

**Curva de aprendizaje.** Cada ciclo la recalcula sobre la misma prueba hacia adelante, y `rinde_mas_muestra` resume su
lectura: sumar muestra todavía baja el error si el MAE con toda la muestra queda por debajo del de 3/4 en más que la
variación entre repeticiones.

**Primer ciclo (10/12).** El retador se entrenó con 4.157 avisos vistos antes del 23/11 y se comparó contra el modelo
publicado (`1d4013af`, 18/11) en 368 avisos nuevos posteriores. Resultado: MAE 598,5 contra 623,8, ΔMAE −25,3 con IC
[−58,3; 8,1]. Gana en el punto pero **no con significancia**, así que la compuerta lo **rechazó** y no se publica nada.

La curva de aprendizaje de esa misma prueba muestra que el MAE baja de 655 (25 % de la muestra) a 602 (50 %) y después
se aplana: 598 con el 75 % y con el 100 %. **Con este tipo de avisos, sumar muestra ya casi no baja el error en avisos
nuevos.** El PSI de precio (0,31) y de latitud (0,39) entre el entrenamiento y la prueba dice que lo que pesa es la
deriva: los avisos nuevos son más caros y están en otras zonas. Por eso el ciclo es útil sobre todo porque sigue al
mercado en el tiempo, no por el volumen. El reentrenamiento queda listo para el momento en que una tirada traiga
evidencia suficiente.

## 6. Pendiente: valor de negocio
La métrica es **minutos ahorrados por búsqueda**: tiempo para llegar a una lista corta de avisos con y sin Lüga. Se mide
con 5 a 10 entrevistas (`docs/guia-entrevistas.md`, `docs/plantillas/registro-entrevistas.csv`). Las hace el equipo.
Este documento no inventa esos números.
