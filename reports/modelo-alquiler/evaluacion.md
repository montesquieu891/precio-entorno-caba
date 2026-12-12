# Evaluación del modelo de alquiler · protocolo único

Generado: 2026-12-12T13:46 · 5680 avisos (4487 grupos) · scikit-learn 1.7.2 · objetivo en ARS/m² por mes

Un solo número por modelo con el mismo protocolo: CV anidada agrupada 5×3. La familia y los
hiperparámetros se eligen en el pliegue interno, y el MAE externo mide el procedimiento que se publica.
Los errores de carga no se ajustan, pero sí se miden. Son precios de publicación, no tasaciones.

## MAE fuera de pliegue (ARS/m² por mes, IC 95 % por grupos)

| Modelo | MAE | IC 95 % | Sin errores de carga | MdAPE | Sesgo mediano | ±20 % | ΔMAE vs comparables |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 4562.9 | 4368.2–4745.2 | 4449.0 | 15.8 % | 0.0 | 61% | — |
| Ridge (log) | 3709.7 | 3559.5–3854.0 | 3622.6 | 12.5 % | 28.4 | 70% | -853.2 [-957.5, -758.1] |
| HGB (USD/m², pérdida absoluta) | 3503.4 | 3347.9–3645.6 | 3418.0 | 11.7 % | 50.2 | 73% | -1059.5 [-1151.6, -966.7] |
| HGB (log) | 3490.8 | 3344.0–3627.2 | 3407.9 | 11.5 % | 95.1 | 73% | -1072.2 [-1174.2, -965.9] |
| LightGBM (log) | 3486.9 | 3337.3–3624.2 | 3405.0 | 11.7 % | 108.3 | 74% | -1076.0 [-1190.2, -968.6] |
| Procedimiento publicado | 3493.9 | 3340.8–3642.1 | 3407.4 | 11.6 % | 57.0 | 73% | -1069.0 [-1164.6, -972.5] |
| Procedimiento · solo campos básicos | 3797.9 | 3636.5–3956.8 | 3707.2 | 12.6 % | 60.8 | 69% | -765.0 [-853.2, -678.6] |
| Procedimiento · básicos + entorno | 3689.0 | 3534.8–3842.5 | 3600.1 | 12.5 % | 293.4 | 70% | -873.9 [-968.7, -782.8] |

Familia elegida por pliegue: 1: HGB (USD/m², pérdida absoluta), 2: HGB (USD/m², pérdida absoluta), 3: HGB (log), 4: HGB (USD/m², pérdida absoluta), 5: HGB (USD/m², pérdida absoluta)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 468 | 3626.6 | 3325.2–4002.7 | 12.0 % | -47.9 |
| migliorisi | 59 | 2415.4 | 1821.6–3120.8 | 8.2 % | 318.6 |
| mob | 1316 | 4410.0 | 4073.5–4748.4 | 12.8 % | 141.6 |
| zonaprop | 3812 | 3178.4 | 3025.7–3357.4 | 11.2 % | 53.6 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Almagro | 185 | 2315.9 | 2039.2–2593.2 | 9.2 % | 176.5 |
| Balvanera | 150 | 2337.7 | 1976.5–2777.8 | 8.8 % | -68.1 |
| Barracas | 122 | 4077.9 | 2750.2–6311.7 | 12.8 % | -232.8 |
| Belgrano | 270 | 4329.5 | 3735.8–4989.2 | 14.5 % | -58.0 |
| Boedo | 93 | 2022.1 | 1704.4–2362.4 | 8.2 % | 481.4 |
| Caballito | 259 | 2850.7 | 2514.4–3199.1 | 10.9 % | 75.2 |
| Chacarita | 107 | 2680.5 | 2224.9–3134.8 | 10.4 % | 52.9 |
| Coghlan | 109 | 3108.9 | 2301.1–4232.3 | 10.0 % | 92.5 |
| Colegiales | 134 | 3754.3 | 3076.0–4520.8 | 13.6 % | 36.2 |
| Constitución | 101 | 2321.9 | 1905.8–2815.4 | 10.2 % | 241.3 |
| Flores | 117 | 2381.1 | 1994.0–2834.9 | 11.5 % | 182.5 |
| Floresta | 96 | 2080.8 | 1660.7–2580.5 | 8.8 % | 108.5 |
| La Boca | 81 | 2339.2 | 1758.5–2969.1 | 9.1 % | 614.4 |
| La Paternal | 91 | 2922.9 | 2453.8–3315.1 | 14.8 % | 543.0 |
| Liniers | 95 | 2384.1 | 1927.9–2842.4 | 10.3 % | -41.2 |
| Mataderos | 81 | 2585.6 | 2046.5–3271.2 | 11.4 % | -41.7 |
| Monte Castro | 80 | 2402.3 | 1970.6–2894.8 | 10.4 % | 431.5 |
| Montserrat | 123 | 3348.5 | 2581.3–4152.2 | 12.5 % | 190.0 |
| Núñez | 182 | 4348.5 | 3635.9–5237.6 | 13.2 % | -649.3 |
| Palermo | 404 | 5934.2 | 5249.7–6623.1 | 16.3 % | 81.9 |
| Parque Avellaneda | 56 | 1738.6 | 1308.0–2177.7 | 8.9 % | 200.9 |
| Parque Chacabuco | 96 | 2198.1 | 1639.0–2846.1 | 7.9 % | -130.5 |
| Parque Chas | 89 | 2308.7 | 1898.5–2750.6 | 8.3 % | -236.5 |
| Parque Patricios | 101 | 2279.0 | 1900.1–2665.2 | 11.4 % | -197.4 |
| Puerto Madero | 171 | 11176.5 | 8895.2–14120.9 | 18.2 % | 385.6 |
| Recoleta | 297 | 4930.1 | 4278.9–5706.4 | 14.8 % | -121.6 |
| Retiro | 134 | 5299.2 | 4338.4–6395.8 | 17.0 % | 55.1 |
| Saavedra | 129 | 2911.3 | 2508.4–3279.6 | 11.9 % | 353.7 |
| San Cristóbal | 103 | 2400.3 | 2011.4–2795.1 | 10.3 % | -305.1 |
| San Nicolás | 140 | 2947.8 | 2485.0–3436.5 | 12.1 % | 48.2 |
| San Telmo | 127 | 2939.9 | 2453.3–3519.4 | 12.2 % | 212.5 |
| Villa Crespo | 194 | 2863.6 | 2393.1–3391.6 | 9.4 % | -0.9 |
| Villa Devoto | 131 | 3684.5 | 2919.8–4522.8 | 11.3 % | -5.1 |
| Villa General Mitre | 65 | 2036.6 | 1628.9–2546.4 | 9.5 % | 525.8 |
| Villa Lugano | 86 | 1910.6 | 1437.8–2472.1 | 9.3 % | 348.0 |
| Villa Luro | 94 | 3491.0 | 2694.3–4500.2 | 13.5 % | -155.2 |
| Villa Ortúzar | 109 | 3568.6 | 2915.7–4350.5 | 11.7 % | 283.8 |
| Villa Pueyrredón | 105 | 2143.1 | 1815.8–2496.2 | 9.6 % | 96.1 |
| Villa Santa Rita | 89 | 2062.0 | 1670.4–2455.6 | 7.3 % | 58.2 |
| Villa Urquiza | 187 | 2831.7 | 2467.0–3222.5 | 11.3 % | -22.6 |
| Villa del Parque | 120 | 2495.2 | 2045.7–3000.9 | 10.0 % | 194.3 |
| Vélez Sarsfield | 64 | 2086.6 | 1599.2–2541.0 | 10.9 % | 191.1 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 1894 | 5480.5 | 5126.0–5851.0 | 14.2 % | -115.1 |
| bajo | 1894 | 2346.9 | 2226.6–2466.9 | 11.0 % | 51.5 |
| medio | 1892 | 2653.4 | 2542.3–2788.2 | 10.3 % | 173.2 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 4091 | 3265.0 | 3112.3–3431.0 | 11.4 % | 76.1 |
| incremental | 984 | 4275.2 | 3928.0–4652.1 | 12.5 % | -63.4 |
| stock | 605 | 3770.7 | 3366.7–4202.5 | 11.3 % | 18.6 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 3551 | 3156.0 | 2981.5–3332.4 | 11.1 % | 58.0 |
| sin antigüedad | 2129 | 4057.4 | 3830.7–4284.8 | 12.5 % | 48.8 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 469 | 4089.9 | 3497.5–4762.6 | 12.7 % | -488.8 |
| sin pin exacto | 512 | 3539.8 | 3185.6–3920.0 | 11.2 % | 269.0 |
| unidad suelta | 4699 | 3429.4 | 3277.1–3590.2 | 11.6 % | 85.9 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4384 avisos vistos antes del 2026-12-07 y prueba con 321 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (USD/m², pérdida absoluta)).

- Procedimiento: MAE 4078.8 [3526.4, 4727.3], sesgo mediano 670.3
- Comparables: MAE 5251.1
- ΔMAE: -1172.3 [-1540.5, -813.5]
- Avisos nuevos con p menor 0.05: 6.9% [4.6%, 10.2%] (esperado 5%)
- Avisos nuevos con p menor 0.10: 13.7% [10.4%, 17.9%] (esperado 10%; la alerta daría más falsas gangas que las prometidas)

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-17, 188 avisos nuevos): vida media 7 días; sesgo log reciente -0.0004.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 4182.1 | 452.9 | 103.3 [-65.1, 285.4] | no |
| Corrección de sesgo reciente | 4077.7 | 663.0 | -1.1 [-2.1, 0.0] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 15.0% [11.5%, 19.3%] | 11.8% [8.7%, 15.8%] | 46% |
| cv | 7.5% [5.1%, 10.9%] | 6.9% [4.6%, 10.2%] | 56% |
| reciente | 6.2% [4.1%, 9.4%] | 6.2% [4.1%, 9.4%] | 59% |
| cv · emprendimiento (3+ avisos en el edificio) | 9.3% [3.7%, 21.6%] | 2.3% [0.4%, 12.1%] | 52% |
| cv · sin pin exacto | 7.7% [2.1%, 24.1%] | 7.7% [2.1%, 24.1%] | 54% |
| cv · unidad suelta | 7.1% [4.6%, 11.0%] | 7.5% [4.9%, 11.5%] | 57% |

## Sensibilidad espacial

Misma configuración (HGB (USD/m², pérdida absoluta)): MAE 3500.1 con pliegues por grupo y 3574.1 con pliegues por celda de ~1 km (optimismo 74.0 ARS/m² por mes).
