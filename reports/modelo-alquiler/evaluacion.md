# Evaluación del modelo de alquiler · protocolo único

Generado: 2026-12-14T19:53 · 16863 avisos (11086 grupos) · scikit-learn 1.7.2 · objetivo en ARS/m² por mes

Un solo número por modelo con el mismo protocolo: CV anidada agrupada 5×3. La familia y los
hiperparámetros se eligen en el pliegue interno, y el MAE externo mide el procedimiento que se publica.
Los errores de carga no se ajustan, pero sí se miden. Son precios de publicación, no tasaciones.

## MAE fuera de pliegue (ARS/m² por mes, IC 95 % por grupos)

| Modelo | MAE | IC 95 % | Sin errores de carga | MdAPE | Sesgo mediano | ±20 % | ΔMAE vs comparables |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 5445.9 | 5240.1–5668.5 | 5364.7 | 16.5 % | -2.2 | 58% | — |
| Ridge (log) | 4326.3 | 4162.9–4515.9 | 4261.1 | 12.7 % | 46.4 | 69% | -1119.5 [-1222.8, -1031.4] |
| HGB (USD/m², pérdida absoluta) | 3992.3 | 3837.5–4170.9 | 3935.6 | 11.7 % | 21.7 | 73% | -1453.5 [-1557.9, -1354.5] |
| HGB (log) | 3909.7 | 3769.6–4068.2 | 3859.4 | 11.5 % | 86.7 | 73% | -1536.2 [-1652.4, -1427.8] |
| LightGBM (log) | 3926.9 | 3794.5–4076.2 | 3874.3 | 11.6 % | 102.9 | 73% | -1519.0 [-1638.2, -1407.3] |
| Procedimiento publicado | 3909.7 | 3769.6–4068.2 | 3859.4 | 11.5 % | 86.7 | 73% | -1536.2 [-1652.4, -1427.8] |
| Procedimiento · solo campos básicos | 4491.8 | 4336.2–4673.5 | 4438.3 | 13.7 % | 456.6 | 66% | -954.0 [-1057.0, -856.9] |
| Procedimiento · básicos + entorno | 4352.3 | 4201.1–4534.9 | 4302.5 | 13.4 % | 598.7 | 67% | -1093.5 [-1201.6, -989.7] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 501 | 3679.2 | 3348.4–4072.3 | 11.9 % | -86.3 |
| migliorisi | 60 | 2600.9 | 1993.3–3370.2 | 9.0 % | 765.8 |
| mob | 1432 | 4230.2 | 3928.9–4516.4 | 12.7 % | 171.3 |
| zonaprop | 14845 | 3892.3 | 3735.2–4061.0 | 11.4 % | 80.8 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Almagro | 845 | 2492.6 | 2305.0–2702.4 | 9.8 % | 285.6 |
| Balvanera | 592 | 2623.4 | 2305.9–3018.1 | 10.5 % | 98.2 |
| Barracas | 251 | 3459.7 | 2632.2–4682.1 | 12.0 % | -290.0 |
| Belgrano | 1196 | 4574.6 | 4210.5–4967.2 | 13.4 % | -31.3 |
| Boedo | 197 | 2079.0 | 1799.9–2421.1 | 9.2 % | -166.4 |
| Caballito | 1172 | 2659.7 | 2472.1–2875.7 | 9.7 % | 126.4 |
| Chacarita | 186 | 3020.3 | 2592.2–3503.6 | 10.7 % | -287.2 |
| Coghlan | 175 | 3218.8 | 2398.9–4411.6 | 9.6 % | 348.2 |
| Colegiales | 468 | 4546.0 | 3844.5–5290.5 | 12.5 % | -35.8 |
| Constitución | 135 | 2215.7 | 1841.5–2615.2 | 11.1 % | 161.9 |
| Flores | 572 | 2175.7 | 1986.6–2359.4 | 9.5 % | -42.2 |
| Floresta | 194 | 1833.0 | 1592.1–2137.6 | 8.3 % | 89.0 |
| La Boca | 85 | 3364.4 | 1895.0–5342.4 | 11.4 % | 669.1 |
| La Paternal | 118 | 2747.0 | 2201.9–3389.5 | 12.2 % | 370.4 |
| Liniers | 159 | 2391.0 | 1979.5–2948.2 | 10.0 % | 1.0 |
| Mataderos | 94 | 2363.5 | 1916.3–2904.2 | 9.6 % | 171.9 |
| Monte Castro | 107 | 2019.5 | 1649.7–2423.3 | 8.5 % | 15.0 |
| Montserrat | 367 | 3932.4 | 3370.5–4518.3 | 13.9 % | 429.0 |
| Núñez | 802 | 4481.5 | 4050.7–4890.4 | 12.8 % | -47.9 |
| Palermo | 1353 | 5247.5 | 4848.1–5715.3 | 13.8 % | -49.3 |
| Parque Avellaneda | 60 | 1795.4 | 1385.2–2203.4 | 9.8 % | 246.5 |
| Parque Chacabuco | 179 | 2119.2 | 1707.1–2603.2 | 8.3 % | 5.7 |
| Parque Chas | 112 | 2467.0 | 2132.2–2851.7 | 8.8 % | 325.1 |
| Parque Patricios | 143 | 2119.5 | 1795.7–2444.7 | 9.5 % | -274.7 |
| Puerto Madero | 981 | 11052.3 | 9764.0–12673.2 | 18.3 % | 539.4 |
| Recoleta | 1157 | 4935.5 | 4539.1–5366.1 | 14.5 % | 149.0 |
| Retiro | 474 | 5404.0 | 4772.6–6158.6 | 17.6 % | 273.7 |
| Saavedra | 300 | 2967.3 | 2601.8–3399.5 | 10.5 % | 154.9 |
| San Cristóbal | 249 | 2307.4 | 1975.9–2673.3 | 9.2 % | -16.8 |
| San Nicolás | 467 | 3322.2 | 2799.6–4029.0 | 12.3 % | 135.8 |
| San Telmo | 362 | 3256.0 | 2849.3–3720.8 | 11.7 % | 241.5 |
| Villa Crespo | 673 | 3039.1 | 2730.3–3369.7 | 10.6 % | -218.3 |
| Villa Devoto | 384 | 3981.9 | 3242.8–4793.5 | 13.4 % | 361.7 |
| Villa General Mitre | 72 | 1744.8 | 1395.9–2232.0 | 7.6 % | 141.5 |
| Villa Lugano | 110 | 2026.6 | 1597.1–2525.6 | 9.8 % | -73.5 |
| Villa Luro | 169 | 3043.7 | 2463.0–3709.6 | 10.2 % | 309.4 |
| Villa Ortúzar | 149 | 3219.7 | 2655.7–3881.4 | 10.5 % | -197.9 |
| Villa Pueyrredón | 214 | 2164.6 | 1921.7–2430.8 | 9.3 % | 170.0 |
| Villa Santa Rita | 116 | 2269.5 | 1917.0–2643.5 | 10.1 % | -113.2 |
| Villa Urquiza | 917 | 2684.2 | 2498.2–2890.0 | 9.6 % | 168.9 |
| Villa del Parque | 317 | 2384.9 | 2106.3–2678.1 | 9.9 % | 258.1 |
| Vélez Sarsfield | 71 | 1994.4 | 1641.9–2338.6 | 11.1 % | -57.5 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 5621 | 6640.1 | 6306.0–7008.2 | 14.7 % | 173.6 |
| bajo | 5621 | 2238.5 | 2175.1–2301.2 | 10.1 % | -15.2 |
| medio | 5621 | 2850.4 | 2758.9–2941.0 | 10.4 % | 145.1 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 275 | 3921.9 | 3436.1–4425.2 | 13.7 % | 466.0 |
| incremental | 2093 | 3214.0 | 3012.5–3420.0 | 11.1 % | -88.1 |
| stock | 14495 | 4009.9 | 3865.4–4184.0 | 11.5 % | 111.6 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 13338 | 3683.7 | 3535.4–3847.3 | 11.1 % | 88.4 |
| sin antigüedad | 3525 | 4764.7 | 4507.0–5065.9 | 13.0 % | 77.4 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 3157 | 5759.4 | 5256.6–6437.5 | 13.7 % | 169.0 |
| sin pin exacto | 951 | 3701.7 | 3417.9–3978.2 | 11.9 % | 98.2 |
| unidad suelta | 12755 | 3467.3 | 3380.6–3560.2 | 11.0 % | 66.8 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4248 avisos vistos antes del 2026-11-29 y prueba con 974 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (USD/m², pérdida absoluta)).

- Procedimiento: MAE 3590.1 [3261.1, 4001.3], sesgo mediano -68.2
- Comparables: MAE 4704.1
- ΔMAE: -1114.0 [-1333.0, -911.2]
- Avisos nuevos con p menor 0.05 (calibración `cv`): 6.4% [5.0%, 8.1%] (esperado 5%)
- Avisos nuevos con p menor 0.10 (calibración `cv`): 11.5% [9.7%, 13.7%] (esperado 10%)
- Avisos nuevos con p menor 0.05 (calibración `reciente`): 5.6% [4.3%, 7.2%] (esperado 5%)
- Avisos nuevos con p menor 0.10 (calibración `reciente`): 8.5% [6.9%, 10.4%] (esperado 10%)
- Calibración de la alerta elegida: `reciente`

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-19, 774 avisos nuevos): vida media sin pesos; sesgo log reciente -0.0038.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 3590.1 | -68.2 | 0.0 [0.0, 0.0] | no |
| Corrección de sesgo reciente | 3593.5 | -134.2 | 3.4 [-1.9, 8.8] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 16.5% [14.3%, 19.0%] | 16.8% [14.6%, 19.3%] | 36% |
| cv | 11.4% [9.6%, 13.5%] | 10.9% [9.1%, 13.0%] | 46% |
| reciente | 9.5% [7.9%, 11.6%] | 8.2% [6.6%, 10.1%] | 51% |
| cv · emprendimiento (3+ avisos en el edificio) | 8.5% [4.7%, 15.0%] | 7.7% [4.1%, 14.0%] | 48% |
| cv · sin pin exacto | 20.4% [11.8%, 32.9%] | 11.1% [5.2%, 22.2%] | 47% |
| cv · unidad suelta | 11.2% [9.2%, 13.6%] | 11.3% [9.3%, 13.7%] | 45% |

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 3911.0 con pliegues por grupo y 4161.8 con pliegues por celda de ~1 km (optimismo 250.8 ARS/m² por mes).
