# Evaluación del modelo · protocolo único

Generado: 2026-12-11T22:58 · 7834 avisos (6025 grupos) · scikit-learn 1.7.2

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
| Mediana de comparables | 635.0 | 613.3–658.0 | 613.9 | 18.1 % | -4.5 | 54% | — |
| Ridge (log) | 497.3 | 481.0–514.1 | 481.0 | 14.2 % | 12.4 | 65% | -137.7 [-151.5, -124.0] |
| HGB (USD/m², pérdida absoluta) | 428.5 | 411.8–445.2 | 411.5 | 11.7 % | 4.8 | 72% | -206.5 [-219.8, -193.5] |
| HGB (log) | 402.0 | 386.3–417.0 | 386.5 | 11.2 % | -16.6 | 74% | -233.1 [-249.3, -218.1] |
| LightGBM (log) | 406.7 | 390.7–423.0 | 390.4 | 11.3 % | -19.1 | 74% | -228.3 [-243.9, -213.2] |
| Procedimiento publicado | 402.0 | 386.3–417.0 | 386.5 | 11.2 % | -16.6 | 74% | -233.1 [-249.3, -218.1] |
| Procedimiento · solo campos básicos | 565.4 | 546.3–584.1 | 549.1 | 16.1 % | -14.1 | 59% | -69.6 [-81.8, -58.4] |
| Procedimiento · básicos + entorno | 507.5 | 492.1–523.4 | 493.2 | 14.7 % | -60.4 | 64% | -127.5 [-142.3, -114.0] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 3117 | 423.9 | 402.0–445.7 | 10.3 % | -24.2 |
| migliorisi | 424 | 331.0 | 296.6–363.3 | 9.5 % | -10.5 |
| remax | 917 | 427.4 | 394.7–461.1 | 12.6 % | 15.5 |
| zonaprop | 3358 | 380.1 | 358.6–403.3 | 11.8 % | -19.7 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Agronomía | 87 | 318.0 | 246.8–396.9 | 11.5 % | -44.1 |
| Almagro | 359 | 298.1 | 270.1–326.4 | 9.4 % | -24.9 |
| Balvanera | 286 | 300.6 | 264.6–337.9 | 10.7 % | -28.4 |
| Barracas | 127 | 317.3 | 268.7–372.3 | 12.1 % | -62.5 |
| Belgrano | 312 | 614.4 | 505.7–724.3 | 12.8 % | -32.5 |
| Boedo | 119 | 262.6 | 213.7–314.5 | 8.6 % | 12.6 |
| Caballito | 511 | 393.3 | 348.0–443.5 | 10.9 % | 11.0 |
| Chacarita | 101 | 505.6 | 371.2–580.1 | 14.6 % | -348.1 |
| Coghlan | 107 | 368.0 | 302.1–440.1 | 9.3 % | 15.0 |
| Colegiales | 138 | 478.9 | 381.1–579.2 | 9.8 % | 11.4 |
| Constitución | 148 | 446.9 | 391.8–507.5 | 27.2 % | 195.0 |
| Flores | 250 | 330.0 | 287.0–376.2 | 11.1 % | -44.6 |
| Floresta | 106 | 371.0 | 251.9–537.3 | 14.6 % | 9.9 |
| La Boca | 89 | 312.8 | 229.5–406.6 | 14.2 % | -41.3 |
| La Paternal | 89 | 344.5 | 261.2–420.6 | 11.3 % | -12.0 |
| Liniers | 87 | 346.5 | 265.4–435.5 | 14.1 % | 13.0 |
| Mataderos | 100 | 347.6 | 270.8–430.3 | 13.1 % | 46.6 |
| Monte Castro | 110 | 306.1 | 250.8–364.0 | 10.9 % | 52.6 |
| Montserrat | 149 | 420.0 | 326.9–530.6 | 14.8 % | 19.4 |
| Nueva Pompeya | 80 | 246.2 | 179.3–330.2 | 14.6 % | 23.5 |
| Núñez | 220 | 548.5 | 467.5–641.1 | 11.4 % | 89.7 |
| Palermo | 712 | 562.4 | 511.1–620.3 | 10.2 % | -18.5 |
| Parque Avellaneda | 76 | 199.1 | 143.5–265.5 | 8.5 % | 1.0 |
| Parque Chacabuco | 100 | 390.8 | 326.6–452.4 | 16.8 % | -37.0 |
| Parque Chas | 86 | 289.9 | 211.6–384.2 | 7.6 % | -134.4 |
| Parque Patricios | 84 | 217.4 | 180.4–262.0 | 9.4 % | -51.8 |
| Puerto Madero | 92 | 1095.2 | 851.4–1347.9 | 14.4 % | 44.2 |
| Recoleta | 324 | 525.1 | 462.4–592.7 | 14.1 % | -73.8 |
| Retiro | 112 | 530.6 | 413.3–673.7 | 13.6 % | -35.2 |
| Saavedra | 161 | 443.4 | 364.0–525.6 | 11.6 % | -103.1 |
| San Cristóbal | 123 | 264.4 | 230.7–301.6 | 10.7 % | 28.6 |
| San Nicolás | 173 | 369.1 | 309.4–441.4 | 15.1 % | 23.3 |
| San Telmo | 136 | 399.0 | 330.9–476.0 | 11.9 % | -39.0 |
| Versalles | 70 | 322.9 | 226.8–432.6 | 13.4 % | 13.1 |
| Villa Crespo | 464 | 295.0 | 267.8–320.7 | 7.5 % | -9.5 |
| Villa Devoto | 183 | 592.0 | 385.5–913.1 | 10.4 % | -39.4 |
| Villa General Mitre | 92 | 218.7 | 190.0–253.1 | 10.6 % | 39.3 |
| Villa Lugano | 93 | 267.7 | 200.7–339.2 | 16.1 % | -33.2 |
| Villa Luro | 102 | 411.7 | 305.3–511.8 | 14.0 % | -51.3 |
| Villa Ortúzar | 117 | 359.7 | 286.5–429.1 | 8.5 % | 59.5 |
| Villa Pueyrredón | 96 | 319.5 | 247.2–387.7 | 9.5 % | -18.0 |
| Villa Real | 64 | 281.0 | 208.9–352.6 | 9.6 % | -36.4 |
| Villa Riachuelo | 33 | 257.2 | 180.2–347.3 | 12.9 % | -26.6 |
| Villa Santa Rita | 101 | 297.6 | 241.5–373.6 | 9.5 % | 19.8 |
| Villa Soldati | 65 | 302.3 | 159.0–489.2 | 15.9 % | 15.7 |
| Villa Urquiza | 303 | 401.4 | 322.8–503.2 | 9.6 % | -91.8 |
| Villa del Parque | 208 | 325.9 | 276.2–373.9 | 10.0 % | -30.8 |
| Vélez Sarsfield | 89 | 183.4 | 143.2–226.4 | 7.3 % | -29.6 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 2611 | 545.8 | 511.5–584.2 | 9.8 % | -29.3 |
| bajo | 2612 | 286.0 | 274.2–298.2 | 13.1 % | -9.2 |
| medio | 2611 | 374.2 | 355.6–391.9 | 10.9 % | -16.0 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 3376 | 383.7 | 362.6–407.6 | 11.9 % | -19.2 |
| incremental | 828 | 439.5 | 393.9–492.4 | 11.3 % | -37.2 |
| stock | 3630 | 410.4 | 392.8–429.4 | 10.6 % | -9.5 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 5450 | 368.4 | 353.2–384.1 | 10.7 % | -13.1 |
| sin antigüedad | 2384 | 478.8 | 450.5–510.1 | 12.6 % | -27.9 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 1089 | 488.6 | 424.6–570.8 | 12.2 % | -98.7 |
| sin pin exacto | 2517 | 384.0 | 368.0–400.4 | 9.4 % | -4.0 |
| unidad suelta | 4228 | 390.3 | 374.7–405.2 | 12.0 % | -7.2 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4360 avisos vistos antes del 2026-11-29 y prueba con 267 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (log)).

- Procedimiento: MAE 588.4 [415.8, 778.3], sesgo mediano -210.4
- Comparables: MAE 772.6
- ΔMAE: -184.1 [-296.3, -72.9]
- Avisos nuevos con p menor 0.05: 4.1% [2.3%, 7.2%] (esperado 5%)
- Avisos nuevos con p menor 0.10: 7.5% [4.9%, 11.3%] (esperado 10%)

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-15, 274 avisos nuevos): vida media sin pesos; sesgo log reciente -0.0267.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 588.4 | -210.4 | 0.0 [0.0, 0.0] | no |
| Corrección de sesgo reciente | 616.1 | -283.8 | 27.7 [5.6, 44.1] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 9.0% [6.1%, 13.0%] | 38.2% [32.6%, 44.2%] | 35% |
| cv | 6.0% [3.7%, 9.5%] | 12.7% [9.3%, 17.3%] | 50% |
| reciente | 5.6% [3.4%, 9.1%] | 31.5% [26.2%, 37.3%] | 46% |
| cv · emprendimiento (3+ avisos en el edificio) | 0.0% [0.0%, 3.7%] | 24.2% [16.9%, 33.5%] | 49% |
| cv · sin pin exacto | 6.1% [2.1%, 16.5%] | 6.1% [2.1%, 16.5%] | 46% |
| cv · unidad suelta | 10.9% [6.5%, 17.8%] | 5.9% [2.9%, 11.6%] | 54% |

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 402.0 con pliegues por grupo y 492.0 con pliegues por celda de ~1 km (optimismo 90.0 USD/m²).
