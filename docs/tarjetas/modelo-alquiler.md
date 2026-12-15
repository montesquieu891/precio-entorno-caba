# Tarjeta del modelo de alquiler

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué es

- **Estima** el alquiler mensual publicado en ARS por m² cubierto, en su primera vista (los avisos en USD se convierten con el oficial del BCRA del día). La unidad de todas las métricas es ARS/m² por mes.
- **Versión** `3691470ae6611f31`: HGB (log), scikit-learn 1.7.2, ajustado el 15/12/2026 con 16.684 avisos (179 errores de carga quedaron fuera del ajuste).
- **Variables:** 27 numéricas (estructura, rasgos de la descripción, entorno, vecinos, edificio y calidad del pin) y, como categóricas, el barrio y la moneda de publicación. Diccionario: [`docs/diccionario-modelo.md`](../diccionario-modelo.md).
- **Lo usan** la web, con el rango en cada aviso e índice por barrio en búsquedas en pesos. No va al Actor de Apify ni a Git: tiene coordenadas e ids de avisos.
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

- 16.863 avisos y 11.086 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 13/12/2026; primera vista por mes: 11/2026 4.305, 12/2026 12.558.
- Fuentes: zonaprop 14.845, mob 1.432, century21 501, migliorisi 60, remax 25.
- Origen: stock 14.495, incremental 2.093, importacion 275 («incremental» = nuevo en el mercado).
- Moneda publicada: ARS 12.869, USD 3.994.

Más detalle en la [tarjeta de datos](datos.md).

## Desempeño: CV anidada agrupada por edificio

16.863 avisos en 11.086 grupos. La familia y los hiperparámetros se eligen en el pliegue interno: el MAE mide el procedimiento que se publica.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 16.863 | 5.445,9 | 5.240,1–5.668,5 | 16,5 % | 58 % | −2,2 | — |
| Ridge (log) | 16.863 | 4.237,5 | 4.079,9–4.422,5 | 12,6 % | 70 % | −7,6 | −1.208,4 [−1.315,3; −1.115,7] |
| HGB (USD/m², pérdida absoluta) | 16.863 | 3.864,0 | 3.725,8–4.021,4 | 11,4 % | 74 % | 18,5 | −1.581,8 [−1.694,0; −1.474,9] |
| HGB (log) | 16.863 | 3.795,8 | 3.668,7–3.940,8 | 11,3 % | 75 % | 40,1 | −1.650,0 [−1.776,1; −1.533,4] |
| LightGBM (log) | 16.863 | 3.798,8 | 3.674,3–3.940,5 | 11,3 % | 75 % | 66,7 | −1.647,0 [−1.771,4; −1.534,0] |
| Procedimiento publicado | 16.863 | 3.795,8 | 3.668,7–3.940,8 | 11,3 % | 75 % | 40,1 | −1.650,0 [−1.776,1; −1.533,4] |
| Procedimiento · solo campos básicos | 16.863 | 4.590,1 | 4.425,0–4.782,4 | 14,1 % | 65 % | 783,7 | −855,8 [−970,7; −745,0] |
| Procedimiento · básicos + entorno | 16.863 | 4.473,8 | 4.322,9–4.664,1 | 13,9 % | 65 % | 891,4 | −972,1 [−1.079,1; −876,7] |

## Prueba hacia adelante (confirmatoria)

Entrena con 4.248 avisos vistos antes del 29/11/2026 y se mide con 974 avisos nuevos en el mercado desde esa fecha, sin los que ya estaban en el entrenamiento con otro id.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 974 | 4.704,1 | 4.299,5–5.166,9 | 16,3 % | 60 % | −84,2 | — |
| Procedimiento publicado | 974 | 3.571,6 | 3.234,6–3.983,7 | 11,6 % | 72 % | 102,2 | −1.132,5 [−1.366,5; −918,9] |

Sesgo mediano = estimación − precio publicado: 102,2 ARS/m² por mes (sobrestima los avisos nuevos).

**Por fuente**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| zonaprop | 803 | 3.506,2 | 3.102,4–4.018,2 | 11,2 % | 73 % | 67,4 | — |
| century21 | 89 | 4.045,3 | 3.403,9–4.774,4 | 13,7 % | 66 % | 336,2 | — |
| mob | 82 | 3.697,9 | 2.971,2–4.565,7 | 13,5 % | 67 % | 655,9 | — |

**Por tipo de unidad**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| unidad suelta | 803 | 3.552,2 | 3.170,7–4.036,4 | 11,4 % | 72 % | 84,9 | — |
| emprendimiento (3+ avisos en el edificio) | 117 | 3.676,1 | 2.830,8–4.754,2 | 10,6 % | 77 % | −441,8 | — |
| sin pin exacto | 54 | 3.633,1 | 2.769,5–4.662,8 | 14,4 % | 65 % | 1.372,9 | — |

## Rango P10–P90 (regresión cuantílica conformalizada)

Cada cola debería dejar afuera el 10 % de los avisos. Calibración elegida: `cv`, dentro de la tolerancia de ±5 puntos por cola.

| Avisos nuevos | n | Por debajo [IC 95 %] | Por encima [IC 95 %] | Ancho relativo mediano |
|---|---|---|---|---|
| todos | 974 | 12,9 % [11,0–15,2] | 10,5 % [8,7–12,6] | 46 % |
| emprendimiento (3+ avisos en el edificio) | 117 | 6,8 % [3,5–12,9] | 6,8 % [3,5–12,9] | 48 % |
| sin pin exacto | 54 | 20,4 % [11,8–32,9] | 13,0 % [6,4–24,4] | 45 % |
| unidad suelta | 803 | 13,3 % [11,1–15,9] | 10,8 % [8,9–13,2] | 45 % |

El rango se muestra solo para los tipos de unidad que cubrieron bien: emprendimiento (3+ avisos en el edificio), unidad suelta.

## Alerta conformal

| Calibración | Umbral | Proporción en avisos nuevos [IC 95 %] | Esperado | ¿Anticonservadora? |
|---|---|---|---|---|
| `cv` (fuera de pliegue) | p < 0,05 | 7,1 % [5,7–8,9] | 5 % | sí |
| `cv` (fuera de pliegue) | p < 0,10 | 12,0 % [10,1–14,2] | 10 % | sí |
| `reciente` (avisos nuevos de la validación interna) | p < 0,05 | 5,6 % [4,3–7,2] | 5 % | no |
| `reciente` (avisos nuevos de la validación interna) | p < 0,10 | 8,9 % [7,3–10,9] | 10 % | no |

El modelo publicado usa la calibración `reciente` (avisos nuevos de la validación interna). La regla: la que menos se pasa de lo prometido en el peor umbral; si ninguna se pasa, `cv`.

## Limitaciones

- El oficial del BCRA reemplaza al MEP, que el BCRA no publica: con una brecha que se mueve, el segmento en dólares puede quedar sesgado.
- No hay pares de duplicados etiquetados de alquiler: los grupos salen de la regla anterior.
- El objetivo no está deflactado: con alquileres en pesos e inflación mensual, el modelo envejece rápido. Hay que deflactar por IPC cuando la base cubra varios meses.
- La base cubre pocas semanas de avisos nuevos: la prueba hacia adelante tiene pocos cientos de avisos y su IC es ancho. El ciclo de reentrenamiento (`entrenamiento.ciclo`) la repite con cada tirada.
- Los avisos de stock viejo (barridos completos) se publicaron antes de entrar a la base: su «primera vista» no es su fecha de publicación. La prueba hacia adelante usa solo avisos nuevos en el mercado.

## Cómo reproducirlo

```
python -m entrenamiento.cotizaciones --desde 2026-10-01
python -m entrenamiento.dataset --operacion alquiler
python -m entrenamiento.evaluar --dataset data/processed/dataset-alquiler/dataset_modelo.csv --informe reports/modelo-alquiler --salida data/processed/evaluacion-alquiler
python -m entrenamiento.entrenar entrenar --dataset data/processed/dataset-alquiler/dataset_modelo.csv --evaluacion reports/modelo-alquiler/evaluacion.json --oof data/processed/evaluacion-alquiler/predicciones_oof.csv --salida data/processed/inferencia-alquiler
python -m precio_entorno.valuaciones --operacion alquiler
```

El notebook [`notebooks/reproduccion.ipynb`](../../notebooks/reproduccion.ipynb) corre todo desde la base y compara las cifras con estas.
