# Diccionario de variables del modelo de precios publicados

Datos: `data/processed/dataset-base/dataset_modelo.csv`, armado con `python -m entrenamiento.dataset` desde la base de
venta. Tiene una fila por aviso y 7.834 avisos en USD (al 11/12/2026, modelo v2: `docs/modelo-venta-v2.md`). El objetivo es **USD por m² cubierto de la
primera publicación vista**. Es un precio de publicación, no un precio de cierre ni una tasación.

La columna «¿Aporta?» sale de la ablación por grupos (`reports/modelo/ablacion.json`, `python -m
entrenamiento.ablacion`). Para cada grupo se quita ese grupo y se mide el ΔMAE fuera de pliegue, con un IC del 95 %
por bootstrap de bloques (edificios). «Sí» quiere decir que sin el grupo el error sube y que el intervalo excluye el 0.

**Alquiler** (`data/processed/dataset-alquiler/`, `python -m entrenamiento.dataset --operacion alquiler`): las mismas
variables, con el objetivo en **ARS por m² cubierto por mes** y estas columnas más. Detalle en
[`docs/modelo-alquiler.md`](modelo-alquiler.md).

| Columna | Tipo | Faltantes | Por qué la uso |
|---|---|---|---|
| `moneda` | ARS / USD | 0 % | Variable categórica del modelo de alquiler: la moneda en que se publicó. Un alquiler en dólares es otro segmento (Palermo, Puerto Madero, Recoleta) y se publica más caro por m² aun convertido. Reemplaza a `currency`: el precio ya está en pesos. |
| `precio_publicado`, `cotizacion` | número | 0 % | El precio original del aviso y el oficial del BCRA del día de su primera vista (1 en los avisos en pesos). La conversión es una vista derivada: el original se conserva. No son variables del modelo. |
| `ajuste_frecuente` (`frequent_adjustment`) | 0/1 | se lee desde el 12/12/2026 | El contrato ajusta cada tres meses o menos (mensual, bimestral, trimestral). Se guarda solo el indicador, nunca el texto. Todavía no es variable: los avisos anteriores no lo tienen. Entra como candidata cuando haya cobertura. |
| `expensas_m2` | ARS/m² por mes | 15 % | Expensas sobre m² cubiertos, calculada igual al entrenar y al predecir (`entrada.DERIVED`). Mide el nivel del edificio (servicios, amenities, portería) que los rasgos no capturan. Quitarla: ΔMAE +72,7 [40,8; 102,5] (`reports/modelo-alquiler/ablacion.json`). Solo alquiler: en venta las expensas faltan en la mayoría de las fuentes. |
| `amueblado` (`furnished`), `temporario` (`short_term`) | 0/1 | 12 % | Se entrega amueblado; es un alquiler temporario. Se leen del título y la descripción desde el 15/12/2026; los avisos anteriores de Zonaprop, del título que trae la URL (`python -m precio_entorno.rasgos_titulo`); las inmobiliarias anteriores quedan sin dato. Un amueblado se publica ~10 % más caro de lo que estimaba el modelo sin la marca. Quitarlas: ΔMAE +34,0 [19,5; 49,2]. |

## Objetivo y claves

| Columna | Tipo | Faltantes | Por qué la uso |
|---|---|---|---|
| `precio_m2` | número (USD/m²) | 0 % | Es lo que el modelo predice. Por m² y no en total, para comparar propiedades de distinto tamaño. Precio de la primera vista: la alerta mira avisos nuevos, y un aviso que sigue publicado semanas suele estar caro (sesgo de supervivencia). |
| `id` | texto `fuente:id` | 0 % | Identifica el aviso. No es variable del modelo. |
| `inmueble` | texto | 0 % | Mismo inmueble publicado en varias fuentes o dos veces en la misma (`entrenamiento/entidades.py`): con el emparejador ajustado sobre pares etiquetados si existe; si no, con la regla gruesa anterior. Sirve para deduplicar alertas y conteos. |
| `edificio` | texto | 0 % | Pines exactos (≤ 15 m de precisión) a menos de 10 m entre sí. Un pin redondeado es su propio edificio: no se puede saber con quién lo comparte. |
| `grupo` | texto | 0 % | Bloque de partición: une los avisos del mismo inmueble y los del mismo edificio (6.025 bloques). No es variable: hace que un emprendimiento entero quede del mismo lado de cada partición y que los IC remuestreen el edificio. |
| `pin_precision_m` | metros | 6 % | Precisión del pin según los decimales publicados: 111.320 m × 10^(−decimales). No es variable del modelo (candidata, ver abajo); define qué pines cuentan como exactos. |
| `entrena` | sí/no | 0 % | Falso si el aviso tiene un probable error de carga. Ese aviso se mide, pero no se ajusta (ver «Outliers» en `docs/modelo-protocolo-unico.md`). |
| `origen_captura` | stock / incremental / importación | 0 % | Separa los avisos nuevos en el mercado (incremental) del stock viejo. Define la prueba hacia adelante. No es variable del modelo (ver la candidata `origen_nuevo`). |

## Variables del modelo

| Variable | Grupo | Tipo | Faltantes | Transformación | Por qué la uso |
|---|---|---|---|---|---|
| `covered_area` | estructura | m² | 0 % | ninguna | El precio por m² baja con la superficie (economías de escala en la publicación). Es la variable más fuerte dentro del barrio. |
| `total_area_m2` | estructura | m² | 2 % | NaN si falta (el HGB lo trata nativamente) | Un balcón, una terraza o un patio suman metros que no son cubiertos. La relación cubierta/total separa esas propiedades. |
| `rooms` | estructura | entero | 0 % | ninguna | Distribución: a igual superficie, más ambientes es otro producto. También define los comparables de la referencia. |
| `neighborhood` | ubicación | categoría (48) | 0 % | codificación ordinal dentro del pipeline; barrio nuevo → faltante | Nivel de precio del barrio. Es la ubicación que cualquier persona entiende y la que usa la búsqueda guardada. |
| `latitude`, `longitude` | ubicación | grados | 6 % | NaN sin pin publicado | Ubicación fina dentro del barrio: los límites de barrio no son límites de precio. La ablación muestra si repiten lo que ya dice el barrio. |
| `dist_transporte_m` | entorno | metros | 6 % | calculada desde el pin con los puntos guardados en el artefacto | Cercanía al subte y al tren, que es el servicio que más pesa al elegir dónde vivir sin auto. |
| `dist_parque_m` | entorno | metros | 6 % | ídem | Espacio verde cercano (plazas y parques de BA Data). |
| `dist_hospital_m` | entorno | metros | 6 % | ídem | Acceso a salud. También alimenta el filtro «Tengo que ir seguido a un lugar». |
| `gastronomia_500m` | entorno | conteo | 6 % | ídem | Actividad comercial del entorno: restaurantes, cafés y bares de OpenStreetMap a 500 m. |
| `escuelas_500m` | entorno | conteo | 6 % | ídem | Escuelas a 500 m, una necesidad de las familias. |
| `age_years` | edificio | años | 30 % | 0 de Zonaprop → NaN, salvo que la descripción diga «a estrenar» (475 avisos) | Fue la variable más fuerte dentro del barrio en el EDA (rho −0,51). Zonaprop usa 0 por defecto, y tomarlo como «a estrenar» sesgaba el efecto. |
| `garages` | edificio | entero | 43 % | NaN si no se informa | Una cochera incluida sube el precio total. Sin ella, ese valor se carga al m². |
| `new_build` … `rear_facing` (9) | rasgos de la descripción | 1 lo menciona / 0 no | 40 % | NaN sin texto | A estrenar, para reciclar, apto crédito, balcón, terraza, patio, amenities, luminoso, contrafrente: lo que el aviso dice y los campos estructurados no tienen. |
| `ratio_cubierta` | estructura | cociente | 2 % | cubierta / total, calculada igual al entrenar y al predecir (`entrada.DERIVED`) | Explicita la relación que el árbol tenía que aprender cruzando dos variables. Quitarla: ΔMAE +9,5 [4,2; 14,7]. |
| `m2_por_ambiente` | estructura | m² | 0 % | cubierta / ambientes (`entrada.DERIVED`) | Ambientes amplios o chicos a igual superficie: un 3 ambientes de 60 m² es otro producto que uno de 90 m². Quitarla: ΔMAE +5,2 [1,8; 8,6] con los inmuebles de la regla, +0,6 [−2,6; 3,5] con los del emparejador: aporte no robusto, queda por el congelamiento (`docs/modelo-venta-v2.md` §4). |
| `unidades_mismo_edificio` | edificio | conteo | 32 % | avisos con pin exacto en el mismo edificio, vistos hasta el día del aviso (al predecir: la tanda más el entrenamiento); NaN sin pin exacto | Separa la unidad suelta del emprendimiento que lanza 10 unidades juntas, que publica más caro por m². Quitarla: ΔMAE +6,8 [2,3; 11,7] con los inmuebles de la regla, +4,2 [−1,8; 11,0] con los del emparejador. |

**Qué no entra, y por qué:**
- **Fuente del aviso (`agency`).** Estaba como control. Quitarla no cambia el error: ΔMAE −0,8 [−2,8; 1,1]. Salió
  con la misma regla que se aplica a las candidatas. El error por fuente se sigue informando.
- **Delitos registrados.** Con cruce por barrio no superan al placebo (`docs/modelo.md`). Se muestran como contexto,
  con su período y unidad geográfica, pero no entran al modelo.
- **Expensas (en venta), estado y piso.** Faltan en la mayoría de las fuentes (el piso se informa en ~1 % de los
  avisos). En alquiler las expensas vienen en el 85 % de los avisos y entran como `expensas_m2`.
- **Contactos del anunciante.** Nunca se guardan.

## Variables candidatas evaluadas

Cada candidata entra solo si su ΔMAE tiene un intervalo que excluye el 0. Los resultados están en
`reports/modelo/ablacion.json`.

| Candidata | Definición | Por qué se probó |
|---|---|---|
| `vecinos_precio_m2`, `vecinos_n`, `edificio_precio_m2` | mediana de log USD/m² de los 10 pines precisos más cercanos dentro de 500 m, cuántos hay, y la de los de su mismo edificio (25 m); en la evaluación, fuera de pliegue por bloques | Ubicación fina con precios en lugar de coordenadas. ΔMAE −2,0 [−7,3; 3,9]: no entra. Lat/lon y barrio ya capturan casi todo. |
| `pin_precision_m` | ver arriba | Que el modelo pese menos el entorno cuando el pin es dudoso. ΔMAE +2,2 [−0,7; 5,1]; en la segunda corrida −2,8 [−5,7; −0,0], en el borde: no entra (conjunto congelado). |
| `pin_compartido` | avisos con exactamente el mismo pin | Pines genéricos (el centro del barrio, la oficina). ΔMAE +1,2 [−2,5; 5,1]; en la segunda corrida −3,8 [−7,5; −0,4]: no entra (conjunto congelado). |
| Entorno solo con pin preciso | variante: distancias y conteos en NaN si el pin está a más de 150 m | Medir si el entorno de un pin redondeado mete ruido. Empeora: ΔMAE +4,6 [1,4; 7,8]. El entorno aproximado sigue sirviendo. |
| `origen_nuevo` | aviso incremental (nuevo en el mercado) o no | La prueba hacia adelante mostró que el modelo subestima los avisos nuevos (sesgo mediano −186 USD/m²): el precio de entrada al mercado es más alto que el del stock. ΔMAE −0,6 [−2,0; 0,9] y no corrige el sesgo: no entra. |

En la v1, `m2_por_ambiente` dio ΔMAE −2,3 [−4,8; 0,2] y no entró. En la v2, con la partición por edificios,
quitarla sube el error con un IC que excluye el 0, y entró. Es la misma regla aplicada a datos agrupados de otra forma.

El logaritmo del área no se probó: un árbol de decisión es invariante a transformaciones monótonas de una variable.
