# Evaluación del modelo · protocolo único

Generado: 2026-12-10T08:47 · 7834 avisos (7400 grupos) · scikit-learn 1.7.2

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
| Mediana de comparables | 626.3 | 610.2–642.8 | 605.4 | 18.0 % | -4.6 | 55% | — |
| Ridge (log) | 508.0 | 495.5–521.9 | 492.1 | 14.7 % | 7.7 | 64% | -118.4 [-129.4, -107.9] |
| HGB (USD/m², pérdida absoluta) | 403.0 | 392.3–415.1 | 386.4 | 10.7 % | 4.5 | 74% | -223.3 [-234.4, -212.4] |
| HGB (log) | 379.5 | 370.0–390.3 | 364.9 | 10.7 % | -10.7 | 76% | -246.8 [-259.7, -233.9] |
| Procedimiento publicado | 379.5 | 370.0–390.3 | 364.9 | 10.7 % | -10.7 | 76% | -246.8 [-259.7, -233.9] |
| Procedimiento · solo campos básicos | 561.4 | 547.0–576.1 | 545.8 | 16.0 % | -13.7 | 60% | -64.9 [-74.2, -56.1] |
| Procedimiento · básicos + entorno | 501.4 | 489.5–514.0 | 487.6 | 14.4 % | -69.5 | 65% | -125.0 [-135.9, -114.5] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 3117 | 418.6 | 403.4–434.6 | 10.5 % | -16.9 |
| migliorisi | 424 | 345.8 | 316.4–375.2 | 10.6 % | -15.7 |
| remax | 917 | 397.3 | 373.3–424.8 | 11.5 % | 32.8 |
| zonaprop | 3358 | 339.0 | 324.2–354.1 | 10.4 % | -14.6 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Agronomía | 87 | 282.0 | 221.9–349.3 | 9.2 % | -18.5 |
| Almagro | 359 | 312.5 | 285.4–341.4 | 10.4 % | -36.6 |
| Balvanera | 286 | 309.3 | 273.4–345.4 | 11.3 % | -1.9 |
| Barracas | 127 | 338.8 | 287.5–393.2 | 14.5 % | -60.1 |
| Belgrano | 312 | 573.8 | 516.8–638.1 | 11.8 % | 9.0 |
| Boedo | 119 | 270.8 | 227.9–317.4 | 10.0 % | -22.5 |
| Caballito | 511 | 386.8 | 351.2–423.9 | 10.9 % | 4.0 |
| Chacarita | 101 | 341.3 | 280.3–407.6 | 7.9 % | -50.2 |
| Coghlan | 107 | 355.2 | 293.0–422.6 | 9.2 % | -15.7 |
| Colegiales | 138 | 442.3 | 372.5–516.9 | 10.3 % | 35.9 |
| Constitución | 148 | 457.3 | 396.4–520.6 | 25.4 % | 137.2 |
| Flores | 250 | 337.1 | 301.2–376.5 | 12.7 % | -17.1 |
| Floresta | 106 | 293.1 | 236.2–364.1 | 10.7 % | 14.4 |
| La Boca | 89 | 292.7 | 199.7–400.2 | 12.1 % | -10.6 |
| La Paternal | 89 | 343.7 | 279.5–415.0 | 12.9 % | 60.8 |
| Liniers | 87 | 296.4 | 232.6–368.8 | 10.4 % | 8.5 |
| Mataderos | 100 | 300.6 | 257.5–352.9 | 12.7 % | 17.6 |
| Monte Castro | 110 | 249.8 | 208.7–293.8 | 8.9 % | -26.6 |
| Montserrat | 149 | 416.7 | 326.5–512.8 | 14.9 % | -3.4 |
| Nueva Pompeya | 80 | 189.0 | 152.6–231.4 | 11.7 % | 30.0 |
| Núñez | 220 | 524.5 | 447.9–605.2 | 10.6 % | -5.8 |
| Palermo | 712 | 550.4 | 506.2–600.2 | 10.5 % | -7.3 |
| Parque Avellaneda | 76 | 183.7 | 149.4–224.9 | 8.6 % | -59.8 |
| Parque Chacabuco | 100 | 387.6 | 326.1–450.2 | 15.9 % | 0.4 |
| Parque Chas | 86 | 284.8 | 215.7–374.5 | 8.8 % | -72.7 |
| Parque Patricios | 84 | 201.0 | 168.8–235.2 | 9.2 % | -18.0 |
| Puerto Madero | 92 | 890.3 | 693.6–1122.2 | 9.2 % | 36.9 |
| Recoleta | 324 | 493.2 | 441.7–546.1 | 13.3 % | -17.0 |
| Retiro | 112 | 520.4 | 435.2–611.6 | 17.2 % | -74.8 |
| Saavedra | 161 | 417.2 | 352.1–492.7 | 10.3 % | -63.5 |
| San Cristóbal | 123 | 253.0 | 210.3–294.7 | 9.3 % | 8.1 |
| San Nicolás | 173 | 387.4 | 327.8–450.0 | 15.2 % | 19.4 |
| San Telmo | 136 | 377.1 | 318.1–444.1 | 10.9 % | -15.8 |
| Versalles | 70 | 257.6 | 206.0–320.0 | 10.3 % | -1.0 |
| Villa Crespo | 464 | 289.5 | 262.4–315.6 | 7.9 % | -16.6 |
| Villa Devoto | 183 | 526.4 | 419.0–669.7 | 9.7 % | -45.2 |
| Villa General Mitre | 92 | 192.7 | 165.9–221.5 | 9.1 % | 7.1 |
| Villa Lugano | 93 | 244.9 | 196.6–298.6 | 15.0 % | -51.9 |
| Villa Luro | 102 | 326.0 | 271.0–387.4 | 11.9 % | -7.5 |
| Villa Ortúzar | 117 | 325.9 | 264.5–392.0 | 8.4 % | 32.8 |
| Villa Pueyrredón | 96 | 322.8 | 257.5–402.3 | 10.0 % | -51.9 |
| Villa Real | 64 | 259.8 | 208.7–318.1 | 10.0 % | -14.6 |
| Villa Riachuelo | 33 | 212.4 | 146.4–278.9 | 8.2 % | -11.1 |
| Villa Santa Rita | 101 | 267.8 | 215.3–328.3 | 8.3 % | 12.1 |
| Villa Soldati | 65 | 270.0 | 180.3–415.0 | 17.6 % | 13.3 |
| Villa Urquiza | 303 | 347.7 | 310.7–386.6 | 7.5 % | -53.9 |
| Villa del Parque | 208 | 305.0 | 266.8–345.8 | 8.7 % | -19.8 |
| Vélez Sarsfield | 89 | 174.5 | 143.0–211.1 | 6.7 % | -22.0 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 2611 | 511.4 | 487.6–534.8 | 9.3 % | -31.0 |
| bajo | 2612 | 277.6 | 266.6–288.9 | 12.1 % | 1.7 |
| medio | 2611 | 349.5 | 335.9–363.9 | 10.2 % | -11.2 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 3376 | 342.7 | 327.3–358.1 | 10.4 % | -14.3 |
| incremental | 828 | 390.5 | 360.1–426.3 | 9.9 % | -32.9 |
| stock | 3630 | 411.2 | 398.1–425.8 | 11.0 % | -1.9 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 5450 | 357.2 | 346.3–368.5 | 10.4 % | -6.5 |
| sin antigüedad | 2384 | 430.4 | 411.2–452.2 | 11.3 % | -23.5 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4360 avisos vistos antes del 2026-11-29 y prueba con 267 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (log)).

- Procedimiento: MAE 687.5 [602.6, 781.8], sesgo mediano -232.3
- Comparables: MAE 772.6
- ΔMAE: -85.1 [-146.7, -20.3]
- Avisos nuevos con p menor 0.05: 4.5% [2.6%, 7.7%] (esperado 5%)
- Avisos nuevos con p menor 0.10: 9.0% [6.1%, 13.0%] (esperado 10%)

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 379.2 con pliegues por grupo y 493.6 con pliegues por celda de ~1 km (optimismo 114.4 USD/m²).
