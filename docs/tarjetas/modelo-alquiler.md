# Tarjeta del modelo de alquiler

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué es

- **Estima** el alquiler mensual publicado en ARS por m² cubierto, en su primera vista (los avisos en USD se convierten con el oficial del BCRA del día). La unidad de todas las métricas es ARS/m² por mes.
- **Versión** `bf5b96add3a63e56`: HGB (log), scikit-learn 1.7.2, ajustado el 12/12/2026 con 5.602 avisos (78 errores de carga quedaron fuera del ajuste).
- **Variables:** 24 numéricas (estructura, rasgos de la descripción, entorno, vecinos, edificio y calidad del pin) y, como categóricas, el barrio y la moneda de publicación. Diccionario: [`docs/diccionario-modelo.md`](../diccionario-modelo.md).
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

- 5.680 avisos y 4.487 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 07/12/2026; primera vista por mes: 11/2026 4.305, 12/2026 1.375.
- Fuentes: zonaprop 3.812, mob 1.316, century21 468, migliorisi 59, remax 25.
- Origen: importacion 4.091, incremental 984, stock 605 («incremental» = nuevo en el mercado).
- Moneda publicada: ARS 4.605, USD 1.075.

Más detalle en la [tarjeta de datos](datos.md).

## Desempeño: CV anidada agrupada por edificio

5.680 avisos en 4.487 grupos. La familia y los hiperparámetros se eligen en el pliegue interno: el MAE mide el procedimiento que se publica.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 5.680 | 4.562,9 | 4.368,2–4.745,2 | 15,8 % | 61 % | 0,0 | — |
| Ridge (log) | 5.680 | 3.709,7 | 3.559,5–3.854,0 | 12,5 % | 70 % | 28,4 | −853,2 [−957,5; −758,1] |
| HGB (USD/m², pérdida absoluta) | 5.680 | 3.503,4 | 3.347,9–3.645,6 | 11,7 % | 73 % | 50,2 | −1.059,5 [−1.151,6; −966,7] |
| HGB (log) | 5.680 | 3.490,8 | 3.344,0–3.627,2 | 11,5 % | 73 % | 95,1 | −1.072,2 [−1.174,2; −965,9] |
| LightGBM (log) | 5.680 | 3.486,9 | 3.337,3–3.624,2 | 11,7 % | 74 % | 108,3 | −1.076,0 [−1.190,2; −968,6] |
| Procedimiento publicado | 5.680 | 3.493,9 | 3.340,8–3.642,1 | 11,6 % | 73 % | 57,0 | −1.069,0 [−1.164,6; −972,5] |
| Procedimiento · solo campos básicos | 5.680 | 3.797,9 | 3.636,5–3.956,8 | 12,6 % | 69 % | 60,8 | −765,0 [−853,2; −678,6] |
| Procedimiento · básicos + entorno | 5.680 | 3.689,0 | 3.534,8–3.842,5 | 12,5 % | 70 % | 293,4 | −873,9 [−968,7; −782,8] |

## Prueba hacia adelante (confirmatoria)

Entrena con 4.384 avisos vistos antes del 07/12/2026 y se mide con 321 avisos nuevos en el mercado desde esa fecha, sin los que ya estaban en el entrenamiento con otro id.

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 321 | 5.251,1 | 4.597,7–6.031,5 | 18,6 % | 54 % | 798,5 | — |
| Procedimiento publicado | 321 | 4.078,8 | 3.526,4–4.727,3 | 13,0 % | 68 % | 670,3 | −1.172,3 [−1.540,5; −813,5] |

Sesgo mediano = estimación − precio publicado: 670,3 ARS/m² por mes (sobrestima los avisos nuevos).

**Por fuente**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| mob | 321 | 4.078,8 | 3.526,4–4.727,3 | 13,0 % | 68 % | 670,3 | — |

**Por tipo de unidad**

| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |
|---|---|---|---|---|---|---|---|
| unidad suelta | 252 | 4.107,5 | 3.523,2–4.793,7 | 13,3 % | 68 % | 623,2 | — |
| emprendimiento (3+ avisos en el edificio) | 43 | 4.193,8 | 2.582,5–6.706,5 | 11,1 % | 67 % | 951,5 | — |
| sin pin exacto | 26 | 3.610,6 | 2.369,9–5.281,4 | 12,8 % | 69 % | 651,1 | — |

## Rango P10–P90 (regresión cuantílica conformalizada)

Cada cola debería dejar afuera el 10 % de los avisos. Calibración elegida: `cv`, dentro de la tolerancia de ±5 puntos por cola.

| Avisos nuevos | n | Por debajo [IC 95 %] | Por encima [IC 95 %] | Ancho relativo mediano |
|---|---|---|---|---|
| todos | 321 | 7,5 % [5,1–10,9] | 6,9 % [4,6–10,2] | 56 % |
| emprendimiento (3+ avisos en el edificio) | 43 | 9,3 % [3,7–21,6] | 2,3 % [0,4–12,1] | 52 % |
| sin pin exacto | 26 | 7,7 % [2,1–24,1] | 7,7 % [2,1–24,1] | 54 % |
| unidad suelta | 252 | 7,1 % [4,6–11,0] | 7,5 % [4,9–11,5] | 57 % |

El rango se muestra solo para los tipos de unidad que cubrieron bien: sin pin exacto, unidad suelta.

## Alerta conformal

| Umbral | Proporción en avisos nuevos [IC 95 %] | Esperado | ¿Anticonservadora? |
|---|---|---|---|
| p < 0,05 | 6,9 % [4,6–10,2] | 5 % | no |
| p < 0,10 | 13,7 % [10,4–17,9] | 10 % | sí |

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
