# Modelo de venta v2

Cifras al 12/12/2026, sobre la base de venta: 7.834 avisos en USD, 48 barrios. Son **precios de publicación**, no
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
| Duplicados | Regla gruesa (barrio, ambientes, m² y precio redondeados) | Emparejador sobre 288 pares etiquetados, con umbral para una precisión ≥ 0,95 (`entrenamiento/entidades.py`, §9) |
| Bloque de partición | Inmueble (7.400, por la regla) | Inmueble (7.390, por el emparejador) **y edificio**: 6.124 bloques |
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
varias unidades, que reúnen 2.590 avisos. Con los inmuebles del emparejador quedan 6.124 bloques. Los pliegues y el
bootstrap van por bloque.

La precisión del pin sale de los decimales publicados. Century 21 redondea a 1–3 decimales en 2.013 de sus 3.111
avisos, y 393 de esos pines están a más de 150 m del punto real. Un pin redondeado no se junta con nadie, porque no se
puede saber con quién comparte edificio.

## 3. Resultados

### 3.1 CV anidada agrupada por bloques

| Modelo | MAE (USD/m²) | IC 95 % | MdAPE | ±20 % | ΔMAE contra comparables |
|---|---|---|---|---|---|
| Mediana de comparables | 636,1 | 614,3–659,9 | 18,1 % | 54 % | — |
| Ridge (log) | 497,9 | 482,6–514,9 | 14,1 % | 65 % | −138,2 [−153,0; −123,7] |
| HGB (USD/m², pérdida absoluta) | 424,5 | 408,8–441,6 | 11,7 % | 72 % | −211,6 [−225,7; −198,1] |
| LightGBM (log) · solo evaluado | 404,7 | 390,2–420,6 | 11,3 % | 74 % | −231,4 [−248,1; −217,0] |
| **HGB (log) = procedimiento publicado** | **404,3** | **390,7–419,5** | **11,4 %** | **74 %** | **−231,7 [−247,5; −216,2]** |

La búsqueda interna eligió HGB (log) en los 5 pliegues. LightGBM no gana, así que no se suma una librería al Actor.

**Por tipo de unidad:**

| | n | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|---|
| Unidad suelta | 4.228 | 390,6 | 375,0–405,9 | −9,1 |
| Sin pin exacto | 2.517 | 394,0 | 377,9–411,1 | −5,9 |
| Emprendimiento (3+ avisos en el edificio) | 1.089 | 481,7 | 413,5–556,1 | −96,2 |

### 3.2 Prueba hacia adelante

Entrena con 4.360 avisos vistos antes del 29/11/2026 y prueba con 267 avisos nuevos en el mercado desde esa fecha, en
177 bloques.

| | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|
| Procedimiento | 588,4 | 419,6–773,2 | −210,4 |
| Comparables | 772,6 | | |
| ΔMAE | −184,1 | −293,1; −73,6 | |

Desglosado por tipo de unidad:
- **Unidad suelta** (119 avisos): MAE 458,6 y sesgo −37.
- **Sin pin exacto** (49): MAE 329,1 y sesgo +70.
- **Emprendimiento** (99 avisos en 13 edificios): MAE 872,9 y sesgo −736. **Todo el sesgo hacia adelante está acá.**

La alerta conformal sigue calibrada en avisos nuevos: marca con p < 0,05 al 3,7 % [2,0 %; 6,8 %] (esperado: 5 %).

**Actualización del 14/12/2026: con los avisos nuevos de Zonaprop.** Hasta esta fecha, la prueba no veía ningún aviso
nuevo de Zonaprop: todos contaban como importados. Con las lecturas de recientes del 6 y 7 de diciembre contadas como
avisos nuevos ([datos](datos.md)), la misma prueba mide con 1.067 avisos en vez de 267:

| | MAE | IC 95 % | Sesgo mediano |
|---|---|---|---|
| Procedimiento | 434,5 | 379,2–503,9 | −46,6 |
| Comparables | 629,4 | | |
| ΔMAE | −194,9 | −234,8; −156,7 | |

- La brecha entre la CV (404) y los avisos nuevos (588) era sobre todo de la muestra chica: con 1.067 avisos queda en 434.
- Zonaprop, 748 avisos: MAE 382,9 y sesgo −19. Century21, 297: MAE 577,2 y sesgo −187.
- Los emprendimientos (224 avisos) siguen subestimados: MAE 586,2 y sesgo −282.
- Alerta: p < 0,05 en el 4,3 % [3,2 %; 5,7 %] de los avisos nuevos. Rango P10–P90: 9,2 % por debajo y 9,5 % por encima.

### 3.3 ¿Mejor que la v1?

La CV de la v1 (379,5) no se puede comparar con la de la v2 (404,3), porque las particiones son distintas. La partición
por edificio es más exigente, y el 379,5 era optimista por la fuga entre unidades del mismo edificio.

Con **la misma partición por bloques y los mismos parámetros**:

| | CV | 267 avisos nuevos |
|---|---|---|
| Variables v1 | 411,0 | 670,2 |
| Variables v2 | 403,5 | 588,1 |
| Diferencia | −7,5 [−14,0; −2,1] | −82,1 |

**La v2 es mejor con significancia en CV.** Hacia adelante baja 82 USD/m², pero esa diferencia no lleva IC: los 267
avisos ya se usaron para diagnosticar el problema de los edificios, así que no son un control limpio. **La confirmación
honesta es la próxima ventana de avisos nuevos**, posteriores al 9/12, que el ciclo (`entrenamiento/ciclo.py`) mide
sin intervención.

## 4. Variables (`python -m entrenamiento.ablacion`)

Hay dos corridas: la primera con los inmuebles de la regla (6.025 bloques), que fijó el conjunto de variables, y la
segunda con los del emparejador (6.124 bloques), con las variables ya congeladas.

| Grupo quitado | ΔMAE · regla | ΔMAE · emparejador |
|---|---|---|
| Barrio | +14,4 [8,1; 20,6] | +10,2 [3,5; 16,9] |
| Latitud y longitud | +12,8 [8,9; 16,7] | +6,4 [2,9; 10,0] |
| Barrio + lat/lon juntos | +85,1 [75,2; 94,6] | +84,9 [74,0; 96,7] |
| Entorno (POI) | +10,4 [6,0; 15,0] | +9,2 [3,9; 14,0] |
| Superficie total y ratio | +36,8 [29,7; 44,0] | +30,4 [22,7; 38,3] |
| Ratio cubierta/total | +9,5 [4,2; 14,7] | +7,1 [1,9; 12,3] |
| m² por ambiente | +5,2 [1,8; 8,6] | +0,6 [−2,6; 3,5] |
| Unidades en el mismo edificio | +6,8 [2,3; 11,7] | +4,2 [−1,8; 11,0] |
| Edificio (antigüedad, cocheras) | +37,5 [31,1; 43,8] | +34,9 [28,4; 41,6] |
| Rasgos de la descripción | +17,6 [13,1; 22,6] | +7,9 [2,9; 12,8] |

| Candidata (ΔMAE al agregarla) | Corrida con la regla | Corrida con el emparejador |
|---|---|---|
| Precio de los vecinos (mediana a 500 m, mismo edificio a 25 m), fuera de pliegue | −2,0 [−7,3; 3,9] | −5,1 [−10,6; 0,4] |
| Precisión del pin | +2,2 [−0,7; 5,1] | −2,8 [−5,7; −0,0] |
| Pin compartido por 5 o más avisos | +1,2 [−2,5; 5,1] | −3,8 [−7,5; −0,4] |
| Variante: entorno solo con pin preciso | +4,6 [1,4; 7,8] | −1,1 [−4,8; 2,7] |

**Lo robusto** son los grupos grandes: ubicación (barrio y coordenadas juntos, +85), superficie, edificio, entorno y
rasgos aportan en las dos corridas. **Lo que no es robusto** son los aportes de menos de ~5 USD/m²: cambiar un poco los
bloques de la partición, de 6.025 a 6.124, alcanza para que `m2_por_ambiente` y `unidades_mismo_edificio` dejen de ser
significativas y para que dos candidatas pasen el borde. A ese tamaño, la selección de a una variable no se puede
identificar con estos datos.

**Decisión: el conjunto queda como se congeló** después de la primera corrida. Perseguir el borde en cada corrida sería
ajustarse al ruido de la partición. La v2 completa le gana a la v1 en la partición nueva (−7,5 [−14,0; −2,1], §3.3). La
próxima ventana de avisos nuevos decide con datos que no se miraron.

Las variables de vecinos se calculan **fuera de pliegue**: cada aviso de entrenamiento ve solo los precios de otros
bloques, porque una codificación que deja afuera solo al propio aviso filtra el precio del vecino de piso. Siguen en el
código y en el artefacto como candidatas: el ciclo las vuelve a medir cuando haya más datos.

**Advertencia sobre la selección.** `m2_por_ambiente` entró después de ver la CV de la v2 (en la v1 había quedado afuera
con −2,3 [−4,8; 0,2]), y la segunda corrida confirma que su aporte está en el ruido. Queda porque el conjunto se
congeló antes de esa corrida, no porque esté demostrado que aporta.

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
| **cv** (elegida) | **5,6 %** [3,4; 9,1] | **12,4 %** [8,9; 16,8] | 50 % |
| reciente | 5,6 % | 31,5 % | 46 % |

Por tipo de unidad, con calibración `cv`:
- **Unidad suelta:** 10,1 % por debajo y 5,9 % por encima.
- **Sin pin exacto:** 6,1 % por debajo y 6,1 % por encima.
- **Emprendimiento:** 0,0 % por debajo y **23,2 % por encima**.

**El servicio muestra el rango solo para los tipos que cubrieron bien** las dos colas (dentro de ±5 puntos), que hoy son
la unidad suelta y el aviso sin pin exacto. Al emprendimiento se le muestra la estimación sin rango (`rango_confiable =
False`): un rango que en avisos nuevos deja afuera a uno de cada cuatro por arriba no se presenta como del 80 %. La
lista de tipos confiables viaja en el artefacto y el ciclo la recalcula en cada reentrenamiento.

## 7. Artefacto y servicio

`python -m entrenamiento.entrenar entrenar` → versión `220276308f862c4c`: HGB (log), learning_rate 0,05, 300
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
- **Duplicados.** El emparejador detecta poco más de un cuarto de los duplicados (§9). Quedan copias sin unir, sobre
  todo de la misma unidad en el mismo edificio, donde lo que decide está en las fotos y el modelo no las tiene.
- **Un mes de datos.** Del 7/11 al 9/12. La deriva temporal real todavía no se puede separar de la composición. El
  ciclo acumula ventanas.
- **Sensibilidad espacial.** Con pliegues por celda de ~1 km el MAE sube a 492,0 (+88,5). Es la cota pesimista para una
  zona sin avisos.

## 9. Resolución de entidades (`reports/datos/entidades.md`)

**Muestra.** 300 pares sorteados entre los 169.766 candidatos (mismo barrio, ambientes a ±1, cubierta a ±15 %), 60 por
tramo del puntaje heurístico. Cada par pesa por todos los de su tramo: en el tramo más bajo, cada par etiquetado
representa a unos 2.600.

**Quién etiquetó.**
- **Regla (`rule_label`):** 136 pares que la ficha ya resuelve. Son 112 distintos (superficie a más de 5 %, precio a
  más de 25 %, o ambientes o antigüedad distintos junto con superficie o precio que no coinciden) y 24 iguales (dos
  fuentes con ambientes, superficie y precio iguales).
- **Una persona, mirando fotos y descripción:** los 164 dudosos y 20 de los de regla, sorteados y sin ver la regla.
- **Auditoría de la regla:** de los 20, 17 se pudieron decidir y la persona coincidió en 16 (94 %, IC 95 % 73–99 %).
  El desacuerdo es un par de dos fuentes con todo igual que eran unidades distintas.
- **Sin decidir:** 12 pares, 6 de ellos porque la ficha ya no estaba publicada. Quedan afuera del ajuste y de la
  medición.
- **Revisión de dos etiquetas.** Dos pares marcados al principio como «mismo inmueble» se revisaron y pasaron a
  «distintos»: uno tenía 46 contra 86 m² totales y distinta cantidad de ambientes; el otro eran dos unidades de un
  emprendimiento. Uno de ellos estaba en el tramo de puntaje más bajo y, por el peso de ese tramo, solo esa etiqueta
  movía el recall de 0,12 a 0,50. **La medición del recall depende mucho de pocos pares de los tramos bajos.**

**Resultado** (precisión y recall ponderados por el diseño, para todos los pares candidatos):

| Método | Precisión | Recall |
|---|---|---|
| Emparejador (umbral 0,897, fuera de pliegue) | 0,967 [0,883; 1,000] | 0,280 [0,204; 0,379] |
| Regla anterior | 0,930 [0,829; 1,000] | 0,211 [0,135; 0,301] |
| Diferencia apareada | +0,037 [0,000; +0,104] | +0,069 [−0,018; +0,162] |

**Decisión.** El emparejador reemplaza a la regla. No es peor en nada, y además une copias de la misma fuente, que la
regla nunca unía. Lo que sí queda medido es su precisión. Que su recall sea mejor **no está demostrado**: el IC de la
diferencia incluye el 0.

**El límite.** Fuera de pliegue, el emparejador detecta 29 de los 54 duplicados del tramo de puntaje más alto, pero solo
1 de los 41 del tramo medio-alto (de 57 pares). Ahí un duplicado y una unidad vecina del mismo edificio tienen los mismos datos: lo que los separa está en
las fotos. Se probó usar la cercanía de los números de aviso, con la idea de que las unidades de un emprendimiento se
cargan una tras otra, y no separa: entre los pares de la misma fuente, los números cercanos aparecen más en los
duplicados (12 contra 6 con hasta 10 de distancia), porque una inmobiliaria que republica una unidad también lo hace
enseguida. Para subir el recall hace falta otra fuente de evidencia, como un hash de las fotos o el texto de la
descripción, y hoy la base no guarda ninguna de las dos.


## 10. Un solo servicio de valuación (D2, `python -m precio_entorno.valuaciones`)

La web, el Actor y las alertas usan las mismas funciones: `inferencia.predict` y `negocio.compare_with_reference`.
La web publicada no puede cargar scikit-learn en Vercel. Por eso las valuaciones se calculan en cada captura
(`actualizar --inferencia`) y quedan en `data/processed/valuaciones/venta.json`, que la API lee y vuelve a leer cuando
el archivo cambia. Solo hay valuaciones con datos reales: la demo es ficticia. Alquiler tiene su propio archivo
(`alquiler.json`) y su propio modelo: [`docs/modelo-alquiler.md`](modelo-alquiler.md). Los importes del archivo van
sin unidad en el nombre (`referencia`, `rango_bajo`, `valor_m2`) y cada aviso trae su `moneda`.

**Qué ve la persona en cada aviso.** La columna «Precio esperado (modelo)» muestra:
- el rango P10–P90 en USD, solo para los tipos de unidad cuyo rango acertó con avisos nuevos (§6). En los edificios con 3
  o más unidades publicadas se muestra solo la estimación;
- cuánto difiere el precio publicado de esa estimación;
- los comparables, al lado, como evidencia;
- la leyenda de que no es tasación, ni precio de cierre, ni dice si conviene;
- una aclaración si el aviso estuvo en el entrenamiento.

**Errores de carga.** Las reglas de `entrada.LOAD_ERROR_RULES` son las mismas en el entrenamiento y en el servicio:
- cubierta menor al 50 % de la total;
- menos de 12 m² por ambiente;
- precio menor al mínimo de la operación: USD 25.000 en venta, ARS 100.000 por mes en alquiler;
- cubierta mayor a 2,5 veces la mediana del barrio y los ambientes. Las medianas viajan en el bundle.

Un aviso marcado queda «sin lectura» y fuera de la familia de Benjamini–Hochberg. Ejemplo: un aviso de 323 m² con
1 ambiente a USD 110.000 salía 92 % por debajo de la referencia, y era un error de carga. Hoy quedan marcados 242 de
7.834 avisos.

**«Debajo de lo esperado» casi nunca aparece, y es correcto.** Con BH al 10 % por barrio, la corrida del 12/12 no marca
ningún aviso:
- 139 avisos están 20 % o más por debajo de la estimación;
- su p-valor conformal más chico es 0,0017;
- el percentil 1 de los residuos de calibración es −0,53 en log, así que un aviso tiene que estar alrededor de 40 % por
  debajo para que sea raro con este modelo.

Un MAE de 400 USD/m² no alcanza para afirmar que un aviso 20 % más barato es una oportunidad. La web lo dice así, en vez
de inventar gangas. La lectura mejora sola cuando el modelo mejora.

### 10.1 Índice hedónico por barrio (`entrenamiento/indice_barrios.py`)

La mediana cruda de un barrio mezcla tamaños y antigüedades distintos. El índice compara lo mismo en todos los barrios:
el modelo pone **una unidad estándar** en la ubicación de cada aviso vigente del barrio. La unidad estándar es:
- 2 ambientes y 50 m² cubiertos;
- total igual a 50 × la mediana de total/cubierta;
- antigüedad mediana;
- unidad suelta, sin cocheras ni rasgos declarados.

El índice es la media geométrica de esas estimaciones.

**Varianza: dos fuentes.**
- **Ubicación.** Bootstrap de Poisson por edificio (pines redondeados a 4 decimales, unos 10 m): una torre con 20
  unidades no cuenta 20 veces.
- **Modelo.** 50 reajustes del modelo sobre remuestreos por bloques. Se calculan al entrenar y viajan en el bundle
  (`indice_incertidumbre`).

Con solo la primera, los IC salían demasiado angostos: no reconocían que el modelo también se equivoca.

**Contracción empírica de Bayes.** Cada barrio se acerca a la media de CABA con peso τ²/(τ²+v). τ² se estima por
momentos: es la varianza real entre barrios, sin el ruido de cada estimación.

**Resultado del 12/12 (modelo `420c822a07bdabcc`, 48 barrios).**

| Barrio | Índice USD/m² | IC 95 % | Peso propio |
|---|---|---|---|
| Villa Soldati | 1.038 | 888–1.214 | 0,91 |
| Caballito | 2.141 | 2.036–2.252 | 0,99 |
| Palermo | 2.876 | 2.710–3.053 | 0,99 |
| Puerto Madero | 3.007 | 2.498–3.621 | 0,87 (sin contraer: 3.210) |

- El ancho mediano del IC es 16 % del valor (de 9 % a 37 %).
- Puerto Madero es el que más se contrae: tiene pocos avisos, casi todos en pocas torres.

La web muestra el índice con su IC en la comparación de barrios, al lado de la mediana cruda, que queda como contexto.

### 10.2 Alertas por inmueble

`alertas.dedupe` usa el emparejador (§9) para agrupar los avisos nuevos por `inmueble_id`.
- Si una búsqueda ya recibió ese inmueble en otra corrida, por otro portal, no se vuelve a alertar.
- Dentro de una misma corrida queda una alerta, con los otros enlaces en «también en».

La entrada del historial guarda cuántas se omitieron (`alertas_repetidas_por_inmueble`). Si el emparejador no está o
falla, las alertas salen igual, sin deduplicar.

**Publicado el 12/12/2026.**
- **Actor:** construcción `77E2rlxl4kUoRFDVV` en la cuenta 2. La prueba con `probar` dio 3.806 referencias con el
  modelo `420c822a07bdabcc`, ahora con las columnas de rango.
- **Web en Vercel:** muestra las valuaciones y el índice.

Al publicar aparecieron dos límites del Actor:
- **Tope de código en línea.** Apify acepta hasta 3 MiB por versión, y el v2 comprimido pesa 5,6 MB. `subir` deja el
  código en un ZIP dentro del almacén privado `luga-actor-analytics-codigo` de la cuenta. La construcción lo baja con
  una URL firmada que abre solo ese registro, igual que hace `apify push`. El Actor sigue cargando
  `modelo/modelo.joblib` y no descarga nada al correr.
- **Memoria.** La distancia a parques compara cada aviso con 231.708 vértices. Con bloques de 256 avisos, el Actor se
  quedaba sin memoria (1 GB). Ahora el bloque se ajusta a la cantidad de puntos: el resultado es idéntico y el pico
  baja a unos 74 MB.

**El modelo no va a Git.** `modelo.joblib` lleva coordenadas y USD/m² de los avisos de entrenamiento, y el repositorio
es público. Vive en disco y en el ZIP del Actor; en Git quedan su huella y sus métricas (`modelo/evaluacion.json`). Las
seis pruebas que cargan el modelo real corren donde se empaquetó, y en la CI se saltean. No hay que exportarlo al
repositorio público de entrega.

Las valuaciones de la web se renuevan con cada `actualizar --inferencia`, y Vercel necesita un nuevo
`python scripts/preparar_vercel.py --desplegar` para mostrarlas.
