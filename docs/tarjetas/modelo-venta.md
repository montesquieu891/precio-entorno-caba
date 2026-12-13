# Tarjeta del modelo de venta

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué es

- **Estima** el precio de publicación de venta en USD por m² cubierto, en su primera vista. La unidad de todas las métricas es USD/m².
- **Versión** `420c822a07bdabcc`: HGB (log), scikit-learn 1.7.2, ajustado el 12/12/2026 con 7.592 avisos (242 errores de carga quedaron fuera del ajuste).
- **Variables:** 24 numéricas (estructura, rasgos de la descripción, entorno, vecinos, edificio y calidad del pin) y, como categóricas, el barrio. Diccionario: [`docs/diccionario-modelo.md`](../diccionario-modelo.md).
- **Lo usan** el Actor de Apify (inferencia en cada corrida, con salida a Google Sheets y Looker Studio), la web (rango en cada aviso e índice por barrio) y la lectura de las alertas.
- **Protocolo:** CV anidada agrupada 5×3 (entrenamiento.evaluar), con prueba hacia adelante en avisos nuevos en el mercado ([`docs/modelo-protocolo-unico.md`](../modelo-protocolo-unico.md)).

## Uso previsto

- Dar una referencia del precio de publicación esperado para un aviso con estas características y esta ubicación, con un rango P10–P90 donde caen 8 de cada 10 avisos parecidos.
- Ordenar y filtrar avisos: cuánto se aparta un aviso de lo esperado, con un p-valor conformal y control de falsas alarmas (Benjamini–Hochberg por barrio).
- Comparar ubicaciones con el índice por barrio (misma unidad estándar en cada ubicación).

## Fuera de alcance

- No es una tasación ni un precio de cierre: aprende precios **publicados**, que suelen ser más altos que los de operación.
- No dice si un aviso conviene ni si es una oportunidad: «debajo de lo esperado» exige un desvío grande y pasar el control de falsas alarmas.
- No sirve para casas, PH, locales ni para fuera de CABA: se entrenó solo con departamentos de los 48 barrios.
- No usa ni infiere datos personales. Los delitos registrados se muestran como contexto, con su período y unidad geográfica, pero no son variable del modelo: no superaron al placebo.

## Datos

- 7.834 avisos y 6.124 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 07/12/2026; primera vista por mes: 11/2026 4.516, 12/2026 3.318.
- Fuentes: zonaprop 3.358, century21 3.117, remax 917, migliorisi 424, clarin 18.
- Origen: stock 3.630, importacion 3.376, incremental 828 («incremental» = nuevo en el mercado).

Más detalle en la [tarjeta de datos](datos.md).

## Desempeño: CV anidada agrupada por edificio

7.834 avisos en 6.124 grupos. La familia y los hiperparámetros se eligen en el pliegue interno: el MAE mide el procedimiento que se publica.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 7.834 | 636,1 | 614,3–659,9 | 18,1 % | 54 % | −4,0 | — |
| Ridge (log) | 7.834 | 497,9 | 482,6–514,9 | 14,1 % | 65 % | 17,7 | −138,2 [−153,0; −123,7] |
| HGB (USD/m², pérdida absoluta) | 7.834 | 424,5 | 408,8–441,6 | 11,7 % | 72 % | 1,7 | −211,6 [−225,7; −198,1] |
| HGB (log) | 7.834 | 404,3 | 390,7–419,5 | 11,4 % | 74 % | −17,4 | −231,7 [−247,5; −216,2] |
| LightGBM (log) | 7.834 | 404,7 | 390,2–420,6 | 11,3 % | 74 % | −18,9 | −231,4 [−248,1; −217,0] |
| Procedimiento publicado | 7.834 | 404,3 | 390,7–419,5 | 11,4 % | 74 % | −17,4 | −231,7 [−247,5; −216,2] |
| Procedimiento · solo campos básicos | 7.834 | 561,9 | 544,3–582,3 | 16,0 % | 60 % | −7,1 | −74,1 [−85,8; −63,3] |
| Procedimiento · básicos + entorno | 7.834 | 504,2 | 488,6–522,1 | 14,6 % | 64 % | −64,4 | −131,9 [−146,1; −118,2] |

## Prueba hacia adelante (confirmatoria)

Entrena con 4.360 avisos vistos antes del 29/11/2026 y se mide con 267 avisos nuevos en el mercado desde esa fecha, sin los que ya estaban en el entrenamiento con otro id.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 267 | 772,6 | 593,1–920,1 | 21,6 % | 45 % | −382,7 | — |
| Procedimiento publicado | 267 | 588,4 | 419,6–773,2 | 14,5 % | 65 % | −210,4 | −184,1 [−293,1; −73,6] |

Sesgo mediano = estimación − precio publicado: −210,4 USD/m² (subestima los avisos nuevos).

**Por fuente**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| century21 | 247 | 616,4 | 439,1–801,7 | 15,2 % | 64 % | −258,8 | — |
| migliorisi | 20 | 243,4 | 159,3–348,1 | 7,8 % | 85 % | −2,5 | — |

**Por tipo de unidad**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| unidad suelta | 119 | 458,6 | 349,9–620,0 | 12,6 % | 73 % | −37,1 | — |
| emprendimiento (3+ avisos en el edificio) | 99 | 872,9 | 492,2–1.185,7 | 20,2 % | 48 % | −736,2 | — |
| sin pin exacto | 49 | 329,1 | 249,3–409,9 | 10,4 % | 80 % | 70,2 | — |

## Rango P10–P90 (regresión cuantílica conformalizada)

Cada cola debería dejar afuera el 10 % de los avisos. Calibración elegida: `cv`, dentro de la tolerancia de ±5 puntos por cola.

| Avisos nuevos | n | Por debajo [IC 95 %] | Por encima [IC 95 %] | Ancho relativo mediano |
|---|---|---|---|---|
| todos | 267 | 5,6 % [3,4–9,1] | 12,4 % [8,9–16,8] | 50 % |
| emprendimiento (3+ avisos en el edificio) | 99 | 0,0 % [0,0–3,7] | 23,2 % [16,0–32,5] | 49 % |
| sin pin exacto | 49 | 6,1 % [2,1–16,5] | 6,1 % [2,1–16,5] | 47 % |
| unidad suelta | 119 | 10,1 % [5,9–16,8] | 5,9 % [2,9–11,6] | 54 % |

El rango se muestra solo para los tipos de unidad que cubrieron bien: sin pin exacto, unidad suelta.

## Alerta conformal

| Umbral | Proporción en avisos nuevos [IC 95 %] | Esperado | ¿Anticonservadora? |
|---|---|---|---|
| p < 0,05 | 3,7 % [2,0–6,8] | 5 % | no |
| p < 0,10 | 7,5 % [4,9–11,3] | 10 % | no |

## Limitaciones

- Los emprendimientos (3 o más unidades publicadas en el mismo edificio) se publican más caros y con más dispersión; ahí el rango no alcanzó la cobertura nominal y se muestra solo la estimación.
- Una parte de los pines es imprecisa o genérica (ver la tarjeta de datos): las variables espaciales tienen error de medición en esos avisos.
- La base cubre pocas semanas de avisos nuevos: la prueba hacia adelante tiene pocos cientos de avisos y su IC es ancho. El ciclo de reentrenamiento (`entrenamiento.ciclo`) la repite con cada tirada.
- Los avisos de stock viejo (barridos completos) se publicaron antes de entrar a la base: su «primera vista» no es su fecha de publicación. La prueba hacia adelante usa solo avisos nuevos en el mercado.

## Cómo reproducirlo

```
python -m entrenamiento.dataset
python -m entrenamiento.evaluar
python -m entrenamiento.entrenar entrenar
python -m precio_entorno.apify_analytics empaquetar   # publicar requiere autorización
```

El notebook [`notebooks/reproduccion.ipynb`](../../notebooks/reproduccion.ipynb) corre todo desde la base y compara las cifras con estas.
