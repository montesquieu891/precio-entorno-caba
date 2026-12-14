# Evaluación del modelo de venta · protocolo único

Generado: 2026-12-14T20:03 · 7887 avisos (6166 grupos) · scikit-learn 1.7.2 · objetivo en USD/m²

Un solo número por modelo con el mismo protocolo: CV anidada agrupada 5×3. La familia y los
hiperparámetros se eligen en el pliegue interno, y el MAE externo mide el procedimiento que se publica.
Los errores de carga no se ajustan, pero sí se miden. Son precios de publicación, no tasaciones.

Antes había dos números para el «mismo» modelo: 402,6 (benchmark: CV anidada, objetivo log, 10
variables, la mejor de 10 combinaciones elegida sobre las mismas predicciones) y 442,7 (operativo:
una sola partición 80/20, objetivo crudo, 21 variables). No medían lo mismo, y ninguno describía el
artefacto publicado, que se reajusta con todos los datos. Este informe los reemplaza.

## MAE fuera de pliegue (USD/m², IC 95 % por grupos)

| Modelo | MAE | IC 95 % | Sin errores de carga | MdAPE | Sesgo mediano | ±20 % | ΔMAE vs comparables |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 633.9 | 613.5–657.4 | 613.1 | 18.3 % | 0.0 | 54% | — |
| Ridge (log) | 498.2 | 483.4–514.9 | 481.0 | 14.2 % | 11.0 | 65% | -135.7 [-149.9, -122.0] |
| HGB (USD/m², pérdida absoluta) | 426.7 | 410.5–443.9 | 410.3 | 11.7 % | -1.1 | 72% | -207.2 [-219.9, -194.6] |
| HGB (log) | 404.2 | 388.9–420.2 | 389.6 | 11.3 % | -20.7 | 74% | -229.7 [-245.3, -215.6] |
| LightGBM (log) | 406.0 | 390.6–422.9 | 390.9 | 11.4 % | -17.3 | 74% | -227.9 [-244.5, -212.7] |
| Procedimiento publicado | 404.2 | 388.9–420.2 | 389.6 | 11.3 % | -20.7 | 74% | -229.7 [-245.3, -215.6] |
| Procedimiento · solo campos básicos | 564.0 | 547.1–584.3 | 547.0 | 16.0 % | -6.9 | 59% | -69.9 [-81.4, -59.3] |
| Procedimiento · básicos + entorno | 506.2 | 490.2–523.8 | 491.6 | 14.7 % | -67.1 | 64% | -127.7 [-141.5, -115.5] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 3168 | 427.3 | 403.2–453.8 | 10.6 % | -26.4 |
| migliorisi | 426 | 335.4 | 305.7–365.2 | 10.2 % | -29.7 |
| remax | 917 | 428.5 | 396.7–460.4 | 12.7 % | 27.5 |
| zonaprop | 3358 | 380.7 | 360.0–406.1 | 11.8 % | -22.6 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Agronomía | 87 | 283.3 | 223.3–345.9 | 10.5 % | -62.1 |
| Almagro | 361 | 305.5 | 279.2–335.0 | 10.1 % | -24.5 |
| Balvanera | 294 | 321.8 | 283.3–361.5 | 12.9 % | -43.5 |
| Barracas | 128 | 339.0 | 290.9–394.3 | 14.4 % | -29.3 |
| Belgrano | 313 | 634.7 | 523.4–768.5 | 13.3 % | -4.1 |
| Boedo | 119 | 248.5 | 201.7–303.9 | 8.2 % | 8.6 |
| Caballito | 512 | 403.6 | 365.0–450.9 | 10.9 % | -12.2 |
| Chacarita | 101 | 481.5 | 377.1–552.7 | 13.0 % | -268.0 |
| Coghlan | 107 | 361.7 | 289.4–442.5 | 8.9 % | -4.4 |
| Colegiales | 138 | 448.3 | 360.4–548.6 | 8.7 % | 42.9 |
| Constitución | 150 | 442.9 | 388.6–501.6 | 27.0 % | 202.6 |
| Flores | 254 | 337.6 | 292.7–383.5 | 13.2 % | -27.3 |
| Floresta | 106 | 340.1 | 224.0–532.0 | 13.5 % | 15.0 |
| La Boca | 89 | 298.2 | 223.2–396.0 | 13.9 % | 16.3 |
| La Paternal | 89 | 362.9 | 286.4–442.3 | 13.3 % | 21.1 |
| Liniers | 87 | 323.8 | 251.0–407.0 | 13.5 % | -22.2 |
| Mataderos | 100 | 436.2 | 321.7–567.0 | 14.0 % | -15.0 |
| Monte Castro | 110 | 303.7 | 240.0–358.5 | 10.5 % | 16.2 |
| Montserrat | 150 | 431.2 | 335.7–546.8 | 14.4 % | 10.1 |
| Nueva Pompeya | 80 | 216.5 | 165.1–276.7 | 12.6 % | -48.8 |
| Núñez | 226 | 534.7 | 453.5–628.5 | 10.4 % | -8.9 |
| Palermo | 720 | 577.2 | 522.6–637.1 | 10.3 % | -31.8 |
| Parque Avellaneda | 77 | 217.7 | 164.7–289.5 | 9.7 % | -22.4 |
| Parque Chacabuco | 100 | 429.9 | 363.0–489.6 | 19.2 % | 7.1 |
| Parque Chas | 86 | 274.9 | 226.8–331.5 | 8.8 % | -84.7 |
| Parque Patricios | 85 | 211.8 | 172.5–258.5 | 7.5 % | -27.4 |
| Puerto Madero | 92 | 1032.3 | 819.8–1289.6 | 12.7 % | -49.3 |
| Recoleta | 329 | 522.3 | 461.1–578.8 | 13.7 % | -79.2 |
| Retiro | 112 | 493.4 | 379.5–623.2 | 12.9 % | 21.5 |
| Saavedra | 161 | 442.7 | 371.6–515.8 | 12.0 % | -33.7 |
| San Cristóbal | 124 | 275.0 | 235.5–318.2 | 11.6 % | 18.0 |
| San Nicolás | 175 | 369.6 | 305.3–438.5 | 14.3 % | -15.3 |
| San Telmo | 136 | 427.8 | 345.9–508.6 | 11.8 % | -29.2 |
| Versalles | 70 | 299.7 | 226.6–385.2 | 13.5 % | -44.7 |
| Villa Crespo | 468 | 285.4 | 259.3–312.5 | 7.3 % | -3.6 |
| Villa Devoto | 184 | 586.1 | 396.9–889.1 | 10.7 % | -3.6 |
| Villa General Mitre | 92 | 216.4 | 184.5–250.9 | 10.6 % | 0.6 |
| Villa Lugano | 93 | 245.4 | 183.6–305.1 | 14.0 % | -65.9 |
| Villa Luro | 102 | 425.2 | 320.1–533.4 | 15.3 % | -62.5 |
| Villa Ortúzar | 117 | 350.1 | 293.6–416.6 | 9.3 % | 49.4 |
| Villa Pueyrredón | 96 | 351.1 | 273.6–414.5 | 9.9 % | -105.2 |
| Villa Real | 64 | 279.5 | 206.9–343.6 | 11.1 % | -137.2 |
| Villa Riachuelo | 33 | 253.0 | 168.9–330.9 | 14.8 % | -49.8 |
| Villa Santa Rita | 102 | 300.0 | 234.4–381.0 | 10.4 % | -6.2 |
| Villa Soldati | 65 | 293.2 | 190.0–406.3 | 16.8 % | -2.8 |
| Villa Urquiza | 305 | 408.9 | 320.1–512.3 | 9.4 % | -92.3 |
| Villa del Parque | 209 | 320.1 | 276.5–364.4 | 9.8 % | 10.0 |
| Vélez Sarsfield | 89 | 199.9 | 160.1–242.0 | 7.6 % | -8.3 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 2629 | 555.0 | 522.8–592.8 | 10.2 % | -29.2 |
| bajo | 2629 | 287.7 | 276.1–299.4 | 13.0 % | -7.2 |
| medio | 2629 | 369.9 | 353.4–386.5 | 10.7 % | -30.3 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| incremental | 1967 | 412.1 | 384.6–443.4 | 11.9 % | -37.8 |
| stock | 5902 | 399.4 | 384.8–414.6 | 11.1 % | -15.3 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 5486 | 370.7 | 355.0–387.6 | 10.6 % | -18.1 |
| sin antigüedad | 2401 | 480.7 | 452.8–508.5 | 12.9 % | -29.2 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 1092 | 501.1 | 434.7–575.5 | 12.6 % | -89.7 |
| sin pin exacto | 2525 | 390.1 | 374.9–406.5 | 9.8 % | -10.2 |
| unidad suelta | 4270 | 387.8 | 372.2–403.6 | 11.9 % | -12.5 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4360 avisos vistos antes del 2026-11-29 y prueba con 1067 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (log)).

- Procedimiento: MAE 434.5 [379.2, 503.9], sesgo mediano -46.6
- Comparables: MAE 629.4
- ΔMAE: -194.9 [-234.8, -156.7]
- Avisos nuevos con p menor 0.05 (calibración `cv`): 4.5% [3.4%, 5.9%] (esperado 5%)
- Avisos nuevos con p menor 0.10 (calibración `cv`): 8.6% [7.0%, 10.4%] (esperado 10%)
- Avisos nuevos con p menor 0.05 (calibración `reciente`): 3.1% [2.2%, 4.3%] (esperado 5%)
- Avisos nuevos con p menor 0.10 (calibración `reciente`): 5.8% [4.6%, 7.4%] (esperado 10%)
- Calibración de la alerta elegida: `cv`

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-15, 274 avisos nuevos): vida media sin pesos; sesgo log reciente -0.0267.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 434.5 | -46.6 | 0.0 [0.0, 0.0] | no |
| Corrección de sesgo reciente | 447.0 | -115.6 | 12.5 [6.1, 20.1] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 15.8% [13.8%, 18.2%] | 23.8% [21.3%, 26.5%] | 35% |
| cv | 9.2% [7.6%, 11.1%] | 9.5% [7.9%, 11.4%] | 50% |
| reciente | 8.9% [7.3%, 10.8%] | 18.6% [16.3%, 21.0%] | 46% |
| cv · emprendimiento (3+ avisos en el edificio) | 6.2% [3.8%, 10.2%] | 14.3% [10.3%, 19.5%] | 50% |
| cv · sin pin exacto | 9.2% [4.3%, 18.7%] | 7.7% [3.3%, 16.8%] | 47% |
| cv · unidad suelta | 10.0% [8.1%, 12.3%] | 8.2% [6.5%, 10.4%] | 51% |

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 403.7 con pliegues por grupo y 485.0 con pliegues por celda de ~1 km (optimismo 81.3 USD/m²).
