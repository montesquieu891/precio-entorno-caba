# Modelo de venta v2

Cifras al 11/12/2026, sobre la base de venta: 7.834 avisos en USD, 48 barrios. Son **precios de publicación**, no
tasaciones ni precios de cierre. Los delitos registrados no entran al modelo.

El protocolo es el de [`docs/modelo-protocolo-unico.md`](modelo-protocolo-unico.md): CV anidada agrupada 5×3, prueba
hacia adelante con avisos nuevos en el mercado y compuerta campeón/retador. Este documento cuenta qué cambió en la v2 y
por qué.

Informes que lo respaldan:
- [`reports/modelo/evaluacion.md`](../reports/modelo/evaluacion.md): la evaluación;
- [`reports/modelo/ablacion.json`](../reports/modelo/ablacion.json): la ablación;
- [`reports/datos/`](../reports/datos/): la calidad de los datos;
- [`docs/diccionario-modelo.md`](diccionario-modelo.md): el diccionario de variables.

## 1. Qué cambió

| | v1 (10/12) | v2 (11/12) |
|---|---|---|
| Contrato de datos | — | Reglas duras que frenan el dataset y reglas blandas informadas por fuente (`entrenamiento/contrato_datos.py`) |
| Duplicados | Regla gruesa (barrio, ambientes, m² y precio redondeados) | Emparejador sobre pares etiquetados, con umbral para una precisión ≥ 0,95 (`entrenamiento/entidades.py`); la regla queda mientras faltan las etiquetas |
| Bloque de partición | Inmueble (7.400) | Inmueble **y edificio** (6.025 bloques) |
| Variables | 22 | 24: suman `m2_por_ambiente` y `unidades_mismo_edificio` |
| Rango de precio | — | P10–P90 con regresión cuantílica conformalizada (CQR) por tipo de unidad |
| Familias evaluadas | Ridge, HGB (log), HGB (USD/m²) | Las mismas más LightGBM, que solo se evalúa |

## 2. Por qué la partición ahora es por edificio

La prueba hacia adelante de la v1 mostró un sesgo de −232 USD/m² en avisos nuevos, que parecía deriva del mercado. Al
mirar los 267 avisos nuevos posteriores al 29/11:
- **116 estaban en 11 pines con varias unidades.** Dos emprendimientos aportaban 57 avisos a unos 3.950 USD/m²,
  contra una mediana de 3.000 en su barrio.
- Eso no es un mercado que se mueve: es **lanzamientos de emprendimientos**, que publican más caro por m².

Si las unidades de un mismo edificio caen en pliegues distintos, el modelo ve a la vecina de piso al predecir. Por eso:
- el error de CV es optimista;
- los IC por inmueble son demasiado angostos, porque 50 unidades de un edificio no son 50 observaciones independientes.

La v2 arma bloques que unen inmueble y edificio: pines exactos (≤ 15 m) a menos de 10 m entre sí. Hay 907 edificios con
varias unidades, que reúnen 2.590 avisos. Los pliegues y el bootstrap van por bloque.

La precisión del pin sale de los decimales publicados. Century 21 redondea a 1–3 decimales en 2.013 de sus 3.111
avisos, y 393 de esos pines están a más de 150 m del punto real. Un pin redondeado no se junta con nadie, porque no se
puede saber con quién comparte edificio.

## 3. Resultados

### 3.1 CV anidada agrupada por bloques

| Modelo | MAE (USD/m²) | IC 95 % | MdAPE | ±20 % | ΔMAE contra comparables |
|---|---|---|---|---|---|
| Mediana de comparables | 635,0 | 613,3–658,0 | 18,1 % | 54 % | — |
| Ridge (log) | 497,3 | 481,0–514,1 | 14,2 % | 65 % | −137,7 [−151,5; −124,0] |
| HGB (USD/m², pérdida absoluta) | 428,5 | 411,8–445,2 | 11,7 % | 72 % | −206,5 [−219,8; −193,5] |
| LightGBM (log) · solo evaluado | 406,7 | 390,7–423,0 | 11,3 % | 74 % | −228,3 [−243,9; −213,2] |
| **HGB (log) = procedimiento publicado** | **402,0** | **386,3–417,0** | **11,2 %** | **74 %** | **−233,1 [−249,3; −218,1]** |

La búsqueda interna eligió HGB (log) en los 5 pliegues. LightGBM no gana, así que no se suma una librería al Actor.

**Por tipo de unidad:**

| | n | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|---|
| Unidad suelta | 4.228 | 390,3 | 374,7–405,2 | −7,2 |
| Sin pin exacto | 2.517 | 384,0 | 368,0–400,4 | −4,0 |
| Emprendimiento (3+ avisos en el edificio) | 1.089 | 488,6 | 424,6–570,8 | −98,7 |

### 3.2 Prueba hacia adelante

Entrena con 4.360 avisos vistos antes del 29/11/2026 y prueba con 267 avisos nuevos en el mercado desde esa fecha, en
176 bloques.

| | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|
| Procedimiento | 588,4 | 415,8–778,3 | −210,4 |
| Comparables | 772,6 | | |
| ΔMAE | −184,1 | −296,3; −72,9 | |

Desglosado por tipo de unidad:
- **Unidad suelta** (119 avisos): MAE 458,6 y sesgo −37.
- **Sin pin exacto** (49): MAE 329,1 y sesgo +70.
- **Emprendimiento** (99 avisos en 13 edificios): MAE 872,9 y sesgo −736. **Todo el sesgo hacia adelante está acá.**

La alerta conformal sigue calibrada en avisos nuevos: marca con p < 0,05 al 4,1 % [2,3 %; 7,2 %] (esperado: 5 %).

### 3.3 ¿Mejor que la v1?

La CV de la v1 (379,5) no se puede comparar con la de la v2 (402,0), porque las particiones son distintas. La partición
por edificio es más exigente, y el 379,5 era optimista por la fuga entre unidades del mismo edificio.

Con **la misma partición por bloques y los mismos parámetros**:

| | CV | 267 avisos nuevos |
|---|---|---|
| Variables v1 | 411,4 | 670,2 |
| Variables v2 | 402,0 | 588,1 |
| Diferencia | −9,4 [−15,1; −3,8] | −82,1 |

**La v2 es mejor con significancia en CV.** Hacia adelante baja 82 USD/m², pero esa diferencia no lleva IC: los 267
avisos ya se usaron para diagnosticar el problema de los edificios, así que no son un control limpio. **La confirmación
honesta es la próxima ventana de avisos nuevos**, posteriores al 9/12, que el ciclo (`entrenamiento/ciclo.py`) mide
sin intervención.

## 4. Variables (`python -m entrenamiento.ablacion`)

Con las variables v2, todos los grupos aportan con un IC que excluye el 0:

| Grupo quitado | ΔMAE | IC 95 % |
|---|---|---|
| Barrio | +14,4 | 8,1; 20,6 |
| Latitud y longitud | +12,8 | 8,9; 16,7 |
| Barrio + lat/lon juntos | +85,1 | 75,2; 94,6 |
| Entorno (POI) | +10,4 | 6,0; 15,0 |
| Superficie total y ratio | +36,8 | 29,7; 44,0 |
| Ratio cubierta/total | +9,5 | 4,2; 14,7 |
| m² por ambiente | +5,2 | 1,8; 8,6 |
| Unidades en el mismo edificio | +6,8 | 2,3; 11,7 |
| Edificio (antigüedad, cocheras) | +37,5 | 31,1; 43,8 |
| Rasgos de la descripción | +17,6 | 13,1; 22,6 |

**Candidatas que no entraron**, con la regla de que un IC que incluye el 0 no entra:

| Candidata | ΔMAE al agregarla | IC 95 % |
|---|---|---|
| Precio de los vecinos (mediana a 500 m, mismo edificio a 25 m), fuera de pliegue | −2,0 | −7,3; 3,9 |
| Precisión del pin | +2,2 | −0,7; 5,1 |
| Pin compartido por 5 o más avisos | +1,2 | −2,5; 5,1 |
| Variante: entorno solo con pin preciso | +4,6 | 1,4; 7,8 (empeora) |

Las variables de vecinos se calculan **fuera de pliegue**: cada aviso de entrenamiento ve solo los precios de otros
bloques, porque una codificación que deja afuera solo al propio aviso filtra el precio del vecino de piso. Siguen en el
código y en el artefacto como candidatas: el ciclo las vuelve a medir cuando haya más datos.

**Advertencia sobre la selección.** `m2_por_ambiente` entró después de ver la CV de la v2 (en la v1 había quedado afuera
con −2,3 [−4,8; 0,2]). La selección de a una variable resultó inestable, porque el ΔMAE de una variable depende de
cuáles otras están. Por eso **el conjunto queda congelado para esta versión**: seguir iterando sobre la misma CV sería
ajustarse a ella.

## 5. Deriva: remedios evaluados que no entraron

Los dos remedios se eligieron con una validación interna anterior al corte (15/11, 274 avisos nuevos) y se midieron en
la prueba hacia adelante. Cada uno entraba solo si bajaba el error con un IC que excluyera el 0.

| Remedio | MAE | ΔMAE contra el procedimiento | Entra |
|---|---|---|---|
| Pesos por recencia (vida media 7, 14 o 30 días) | 588,4 | 0,0: la validación interna eligió no pesar | no |
| Corrección del sesgo reciente | 616,1 | +27,7 [5,6; 44,1] | no (empeora) |

Era lo esperable una vez visto el diagnóstico: el sesgo viene de los emprendimientos, no del tiempo. Corregir la media
de todos castiga a las unidades sueltas, que no tienen sesgo.

## 6. Rango de precio (CQR)

El modelo publica un rango P10–P90 de USD/m², un 80 % nominal con 10 % por cola:
- **Modelo:** HGB con pérdida cuantílica sobre el log del precio, con los hiperparámetros del modelo central.
- **Ajuste:** conformal Mondrian por tipo de unidad. Cada cola se ajusta por separado.
- **Calibración:** se eligió entre residuos fuera de pliegue (`cv`) y avisos recientes (`reciente`), según la cobertura
  hacia adelante.

| Calibración (267 avisos nuevos) | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| Sin conformalizar | 9,0 % | 38,2 % | 35 % |
| **cv** (elegida) | **6,0 %** [3,7; 9,5] | **12,7 %** [9,3; 17,3] | 50 % |
| reciente | 5,6 % | 31,5 % | 46 % |

Por tipo de unidad, con calibración `cv`:
- **Unidad suelta:** 10,9 % por debajo y 5,9 % por encima.
- **Sin pin exacto:** 6,1 % por debajo y 6,1 % por encima.
- **Emprendimiento:** 0,0 % por debajo y **24,2 % por encima**.

**El servicio muestra el rango solo para los tipos que cubrieron bien** las dos colas (dentro de ±5 puntos), que hoy son
la unidad suelta y el aviso sin pin exacto. Al emprendimiento se le muestra la estimación sin rango (`rango_confiable =
False`): un rango que en avisos nuevos deja afuera a uno de cada cuatro por arriba no se presenta como del 80 %. La
lista de tipos confiables viaja en el artefacto y el ciclo la recalcula en cada reentrenamiento.

## 7. Artefacto y servicio

`python -m entrenamiento.entrenar entrenar` → versión `ef14cb42c54fbf61`: HGB (log), learning_rate 0,05, 300
iteraciones, 63 hojas, mínimo 10 por hoja, ajustado con los 7.592 avisos sin errores de carga.

El bundle trae todo lo que el Actor necesita, sin leer archivos nuevos:
- el modelo central;
- `referencias_poi` y `referencias_vecinos`: los pines del entrenamiento, para calcular las mismas variables en
  servicio;
- `intervalo`: los modelos P10 y P90, el ajuste por tipo de unidad y los tipos confiables.

`actores/analytics/src/inferencia.predict` agrega estas columnas: `tipo_unidad`, `rango_confiable`,
`rango_bajo_usd_m2`, `rango_alto_usd_m2`, `rango_bajo_usd` y `rango_alto_usd`.

**Publicar el Actor con este artefacto requiere la autorización explícita del usuario.** Hasta entonces, el Actor
publicado sigue con la v1.

## 8. Limitaciones y pendientes

- **Emprendimientos.** Error alto (MAE 873 hacia adelante) y sesgo fuerte hacia abajo. Una unidad de un lanzamiento
  nuevo no tiene comparables previos en su edificio. Mitigación actual: se muestran sin rango. Pendiente:
  una variable de «primer aviso del edificio» cuando haya más lanzamientos observados.
- **Duplicados.** La v2 usa la regla gruesa hasta que estén las etiquetas. De los 300 pares de la muestra, 136 los
  resuelve una regla con los datos de la ficha (112 distintos y 24 iguales). Una persona etiqueta 184 mirando fotos y
  descripción: los 164 dudosos y 20 de los de regla, sorteados y sin ver la regla, para medir cuánto se equivoca. Con ellas: `python -m
  entrenamiento.entidades ajustar` y regenerar el dataset. La precisión y el recall del emparejador se informan con IC
  en `reports/datos/`.
- **Un mes de datos.** Del 7/11 al 9/12. La deriva temporal real todavía no se puede separar de la composición. El
  ciclo acumula ventanas.
- **Sensibilidad espacial.** Con pliegues por celda de ~1 km el MAE sube a 492,0 (+90). Es la cota pesimista para una
  zona sin avisos.
