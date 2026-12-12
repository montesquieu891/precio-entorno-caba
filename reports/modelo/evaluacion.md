# Evaluación del modelo · protocolo único

Generado: 2026-12-12T01:35 · 7834 avisos (6124 grupos) · scikit-learn 1.7.2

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
| Mediana de comparables | 636.1 | 614.3–659.9 | 615.1 | 18.1 % | -4.0 | 54% | — |
| Ridge (log) | 497.9 | 482.6–514.9 | 481.1 | 14.1 % | 17.7 | 65% | -138.2 [-153.0, -123.7] |
| HGB (USD/m², pérdida absoluta) | 424.5 | 408.8–441.6 | 407.0 | 11.7 % | 1.7 | 72% | -211.6 [-225.7, -198.1] |
| HGB (log) | 404.3 | 390.7–419.5 | 389.3 | 11.4 % | -17.4 | 74% | -231.7 [-247.5, -216.2] |
| LightGBM (log) | 404.7 | 390.2–420.6 | 388.3 | 11.3 % | -18.9 | 74% | -231.4 [-248.1, -217.0] |
| Procedimiento publicado | 404.3 | 390.7–419.5 | 389.3 | 11.4 % | -17.4 | 74% | -231.7 [-247.5, -216.2] |
| Procedimiento · solo campos básicos | 561.9 | 544.3–582.3 | 545.2 | 16.0 % | -7.1 | 60% | -74.1 [-85.8, -63.3] |
| Procedimiento · básicos + entorno | 504.2 | 488.6–522.1 | 489.8 | 14.6 % | -64.4 | 64% | -131.9 [-146.1, -118.2] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 3117 | 426.7 | 406.0–447.2 | 10.7 % | -22.0 |
| migliorisi | 424 | 343.8 | 314.7–376.5 | 10.1 % | -25.3 |
| remax | 917 | 430.1 | 398.4–461.2 | 12.9 % | 29.6 |
| zonaprop | 3358 | 380.6 | 358.5–407.1 | 11.8 % | -26.5 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Agronomía | 87 | 288.1 | 219.0–354.8 | 9.7 % | -44.4 |
| Almagro | 359 | 307.8 | 282.1–334.0 | 10.7 % | -35.0 |
| Balvanera | 286 | 329.4 | 285.9–378.5 | 11.7 % | -58.1 |
| Barracas | 127 | 319.7 | 275.4–371.2 | 13.5 % | -19.3 |
| Belgrano | 312 | 607.3 | 515.7–696.2 | 12.7 % | -3.4 |
| Boedo | 119 | 274.2 | 225.1–332.6 | 9.4 % | 3.1 |
| Caballito | 511 | 386.8 | 346.6–427.5 | 11.0 % | 4.7 |
| Chacarita | 101 | 471.4 | 389.6–545.2 | 13.7 % | -250.4 |
| Coghlan | 107 | 353.3 | 281.7–431.5 | 8.9 % | 60.0 |
| Colegiales | 138 | 468.0 | 379.7–566.5 | 9.3 % | 49.0 |
| Constitución | 148 | 451.8 | 399.2–505.2 | 26.6 % | 242.2 |
| Flores | 250 | 331.6 | 288.8–379.6 | 11.8 % | -17.6 |
| Floresta | 106 | 354.8 | 232.4–556.0 | 13.0 % | 2.5 |
| La Boca | 89 | 304.5 | 230.4–400.7 | 14.3 % | -30.1 |
| La Paternal | 89 | 330.0 | 258.4–400.5 | 11.8 % | 26.2 |
| Liniers | 87 | 329.1 | 258.0–409.2 | 11.6 % | 11.1 |
| Mataderos | 100 | 368.4 | 289.9–455.8 | 14.3 % | -13.9 |
| Monte Castro | 110 | 279.4 | 228.1–330.6 | 10.0 % | 1.9 |
| Montserrat | 149 | 421.6 | 332.1–529.7 | 14.3 % | -33.4 |
| Nueva Pompeya | 80 | 232.0 | 171.4–298.2 | 14.1 % | 25.1 |
| Núñez | 220 | 551.9 | 464.7–643.1 | 11.7 % | 31.7 |
| Palermo | 712 | 593.4 | 540.7–656.3 | 11.0 % | -32.1 |
| Parque Avellaneda | 76 | 200.4 | 163.3–241.9 | 9.8 % | -75.6 |
| Parque Chacabuco | 100 | 427.6 | 365.3–489.5 | 16.8 % | -29.3 |
| Parque Chas | 86 | 280.7 | 225.2–347.7 | 8.0 % | -105.9 |
| Parque Patricios | 84 | 241.5 | 192.7–288.7 | 11.6 % | -13.1 |
| Puerto Madero | 92 | 1087.8 | 868.4–1329.1 | 14.2 % | 46.0 |
| Recoleta | 324 | 530.7 | 458.5–613.7 | 14.2 % | -74.9 |
| Retiro | 112 | 528.6 | 413.1–658.2 | 15.3 % | -11.8 |
| Saavedra | 161 | 457.8 | 383.1–537.2 | 11.3 % | -93.7 |
| San Cristóbal | 123 | 276.6 | 239.5–316.3 | 12.4 % | 44.9 |
| San Nicolás | 173 | 366.5 | 297.2–433.0 | 14.1 % | -8.8 |
| San Telmo | 136 | 408.1 | 339.3–477.2 | 11.7 % | -35.1 |
| Versalles | 70 | 311.2 | 230.3–403.4 | 12.5 % | -12.0 |
| Villa Crespo | 464 | 292.2 | 267.5–318.1 | 8.1 % | -13.2 |
| Villa Devoto | 183 | 573.4 | 378.9–871.7 | 9.8 % | -23.4 |
| Villa General Mitre | 92 | 218.1 | 186.3–251.7 | 11.8 % | -33.5 |
| Villa Lugano | 93 | 242.8 | 181.3–308.8 | 13.9 % | -33.5 |
| Villa Luro | 102 | 397.7 | 284.0–514.5 | 14.9 % | -1.1 |
| Villa Ortúzar | 117 | 374.2 | 316.1–441.3 | 10.0 % | 34.8 |
| Villa Pueyrredón | 96 | 327.2 | 246.5–402.3 | 8.5 % | -57.8 |
| Villa Real | 64 | 328.6 | 264.7–386.2 | 12.6 % | -131.7 |
| Villa Riachuelo | 33 | 277.5 | 203.6–347.6 | 14.6 % | -72.9 |
| Villa Santa Rita | 101 | 307.9 | 254.3–384.8 | 10.7 % | 70.1 |
| Villa Soldati | 65 | 294.9 | 183.3–425.5 | 13.9 % | 6.0 |
| Villa Urquiza | 303 | 396.0 | 316.4–493.2 | 9.3 % | -79.2 |
| Villa del Parque | 208 | 305.5 | 269.6–344.4 | 9.2 % | -6.4 |
| Vélez Sarsfield | 89 | 192.5 | 154.4–233.3 | 7.3 % | -53.9 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 2612 | 559.0 | 528.0–598.2 | 10.2 % | -31.3 |
| bajo | 2612 | 281.7 | 270.7–292.6 | 12.8 % | -11.3 |
| medio | 2610 | 372.3 | 357.1–390.6 | 11.0 % | -18.9 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 3376 | 384.3 | 363.5–408.8 | 11.8 % | -25.1 |
| incremental | 828 | 441.5 | 392.5–492.4 | 11.6 % | -48.8 |
| stock | 3630 | 414.5 | 398.1–431.3 | 11.0 % | -6.9 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 5450 | 370.9 | 356.3–387.0 | 10.7 % | -14.9 |
| sin antigüedad | 2384 | 480.7 | 451.0–508.8 | 13.0 % | -24.7 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 1089 | 481.7 | 413.5–556.1 | 12.2 % | -96.2 |
| sin pin exacto | 2517 | 394.0 | 377.9–411.1 | 10.0 % | -5.9 |
| unidad suelta | 4228 | 390.6 | 375.0–405.9 | 12.0 % | -9.1 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4360 avisos vistos antes del 2026-11-29 y prueba con 267 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (log)).

- Procedimiento: MAE 588.4 [419.6, 773.2], sesgo mediano -210.4
- Comparables: MAE 772.6
- ΔMAE: -184.1 [-293.1, -73.6]
- Avisos nuevos con p menor 0.05: 3.7% [2.0%, 6.8%] (esperado 5%)
- Avisos nuevos con p menor 0.10: 7.5% [4.9%, 11.3%] (esperado 10%)

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-15, 274 avisos nuevos): vida media sin pesos; sesgo log reciente -0.0267.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 588.4 | -210.4 | 0.0 [0.0, 0.0] | no |
| Corrección de sesgo reciente | 616.1 | -283.8 | 27.7 [5.7, 45.5] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 9.0% [6.1%, 13.0%] | 38.2% [32.6%, 44.2%] | 35% |
| cv | 5.6% [3.4%, 9.1%] | 12.4% [8.9%, 16.8%] | 50% |
| reciente | 5.6% [3.4%, 9.1%] | 31.5% [26.2%, 37.3%] | 46% |
| cv · emprendimiento (3+ avisos en el edificio) | 0.0% [0.0%, 3.7%] | 23.2% [16.0%, 32.5%] | 49% |
| cv · sin pin exacto | 6.1% [2.1%, 16.5%] | 6.1% [2.1%, 16.5%] | 47% |
| cv · unidad suelta | 10.1% [5.9%, 16.8%] | 5.9% [2.9%, 11.6%] | 54% |

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 403.5 con pliegues por grupo y 492.0 con pliegues por celda de ~1 km (optimismo 88.5 USD/m²).
