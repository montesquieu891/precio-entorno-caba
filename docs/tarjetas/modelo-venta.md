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

- 7.887 avisos y 6.166 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 13/12/2026; primera vista por mes: 11/2026 4.516, 12/2026 3.371.
- Fuentes: zonaprop 3.358, century21 3.168, remax 917, migliorisi 426, clarin 18.
- Origen: stock 5.902, incremental 1.967, importacion 18 («incremental» = nuevo en el mercado).

Más detalle en la [tarjeta de datos](datos.md).

## Desempeño: CV anidada agrupada por edificio

7.887 avisos en 6.166 grupos. La familia y los hiperparámetros se eligen en el pliegue interno: el MAE mide el procedimiento que se publica.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 7.887 | 633,9 | 613,5–657,4 | 18,3 % | 54 % | 0,0 | — |
| Ridge (log) | 7.887 | 498,2 | 483,4–514,9 | 14,2 % | 65 % | 11,0 | −135,7 [−149,9; −122,0] |
| HGB (USD/m², pérdida absoluta) | 7.887 | 426,7 | 410,5–443,9 | 11,7 % | 72 % | −1,1 | −207,2 [−219,9; −194,6] |
| HGB (log) | 7.887 | 404,2 | 388,9–420,2 | 11,3 % | 74 % | −20,7 | −229,7 [−245,3; −215,6] |
| LightGBM (log) | 7.887 | 406,0 | 390,6–422,9 | 11,4 % | 74 % | −17,3 | −227,9 [−244,5; −212,7] |
| Procedimiento publicado | 7.887 | 404,2 | 388,9–420,2 | 11,3 % | 74 % | −20,7 | −229,7 [−245,3; −215,6] |
| Procedimiento · solo campos básicos | 7.887 | 564,0 | 547,1–584,3 | 16,0 % | 59 % | −6,9 | −69,9 [−81,4; −59,3] |
| Procedimiento · básicos + entorno | 7.887 | 506,2 | 490,2–523,8 | 14,7 % | 64 % | −67,1 | −127,7 [−141,5; −115,5] |

## Prueba hacia adelante (confirmatoria)

Entrena con 4.360 avisos vistos antes del 29/11/2026 y se mide con 1.067 avisos nuevos en el mercado desde esa fecha, sin los que ya estaban en el entrenamiento con otro id.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 1.067 | 629,4 | 565,8–693,0 | 19,2 % | 52 % | −76,8 | — |
| Procedimiento publicado | 1.067 | 434,5 | 379,2–503,9 | 11,9 % | 72 % | −46,6 | −194,9 [−234,8; −156,7] |

Sesgo mediano = estimación − precio publicado: −46,6 USD/m² (subestima los avisos nuevos).

**Por fuente**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| zonaprop | 748 | 382,9 | 346,4–421,2 | 11,2 % | 75 % | −19,0 | — |
| century21 | 297 | 577,2 | 412,6–741,7 | 14,5 % | 66 % | −187,2 | — |
| migliorisi | 22 | 262,8 | 172,8–368,4 | 7,8 % | 82 % | −23,1 | — |

**Por tipo de unidad**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| unidad suelta | 778 | 396,9 | 357,7–440,0 | 11,5 % | 74 % | −1,7 | — |
| emprendimiento (3+ avisos en el edificio) | 224 | 586,2 | 387,7–785,0 | 15,1 % | 64 % | −282,0 | — |
| sin pin exacto | 65 | 361,4 | 281,3–448,0 | 11,1 % | 77 % | 60,9 | — |

## Rango P10–P90 (regresión cuantílica conformalizada)

Cada cola debería dejar afuera el 10 % de los avisos. Calibración elegida: `cv`, dentro de la tolerancia de ±5 puntos por cola.

| Avisos nuevos | n | Por debajo [IC 95 %] | Por encima [IC 95 %] | Ancho relativo mediano |
|---|---|---|---|---|
| todos | 1.067 | 9,2 % [7,6–11,1] | 9,5 % [7,9–11,4] | 50 % |
| emprendimiento (3+ avisos en el edificio) | 224 | 6,2 % [3,8–10,2] | 14,3 % [10,3–19,5] | 50 % |
| sin pin exacto | 65 | 9,2 % [4,3–18,7] | 7,7 % [3,3–16,8] | 47 % |
| unidad suelta | 778 | 10,0 % [8,1–12,3] | 8,2 % [6,5–10,4] | 51 % |

El rango se muestra solo para los tipos de unidad que cubrieron bien: sin pin exacto, unidad suelta.

## Alerta conformal

| Calibración | Umbral | Proporción en avisos nuevos [IC 95 %] | Esperado | ¿Anticonservadora? |
|---|---|---|---|---|
| `cv` (fuera de pliegue) | p < 0,05 | 4,5 % [3,4–5,9] | 5 % | no |
| `cv` (fuera de pliegue) | p < 0,10 | 8,6 % [7,0–10,4] | 10 % | no |
| `reciente` (avisos nuevos de la validación interna) | p < 0,05 | 3,1 % [2,2–4,3] | 5 % | no |
| `reciente` (avisos nuevos de la validación interna) | p < 0,10 | 5,8 % [4,6–7,4] | 10 % | no |

El modelo publicado usa la calibración `cv` (fuera de pliegue). La regla: la que menos se pasa de lo prometido en el peor umbral; si ninguna se pasa, `cv`.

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
