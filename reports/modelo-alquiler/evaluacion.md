# Evaluación del modelo de alquiler · protocolo único

Generado: 2026-12-15T14:48 · 16863 avisos (11086 grupos) · scikit-learn 1.7.2 · objetivo en ARS/m² por mes

Un solo número por modelo con el mismo protocolo: CV anidada agrupada 5×3. La familia y los
hiperparámetros se eligen en el pliegue interno, y el MAE externo mide el procedimiento que se publica.
Los errores de carga no se ajustan, pero sí se miden. Son precios de publicación, no tasaciones.

## MAE fuera de pliegue (ARS/m² por mes, IC 95 % por grupos)

| Modelo | MAE | IC 95 % | Sin errores de carga | MdAPE | Sesgo mediano | ±20 % | ΔMAE vs comparables |
|---|---|---|---|---|---|---|---|
| Mediana de comparables | 5445.9 | 5240.1–5668.5 | 5364.7 | 16.5 % | -2.2 | 58% | — |
| Ridge (log) | 4237.5 | 4079.9–4422.5 | 4178.5 | 12.6 % | -7.6 | 70% | -1208.4 [-1315.3, -1115.7] |
| HGB (USD/m², pérdida absoluta) | 3864.0 | 3725.8–4021.4 | 3806.7 | 11.4 % | 18.5 | 74% | -1581.8 [-1694.0, -1474.9] |
| HGB (log) | 3795.8 | 3668.7–3940.8 | 3744.1 | 11.3 % | 40.1 | 75% | -1650.0 [-1776.1, -1533.4] |
| LightGBM (log) | 3798.8 | 3674.3–3940.5 | 3741.6 | 11.3 % | 66.7 | 75% | -1647.0 [-1771.4, -1534.0] |
| Procedimiento publicado | 3795.8 | 3668.7–3940.8 | 3744.1 | 11.3 % | 40.1 | 75% | -1650.0 [-1776.1, -1533.4] |
| Procedimiento · solo campos básicos | 4590.1 | 4425.0–4782.4 | 4538.2 | 14.1 % | 783.7 | 65% | -855.8 [-970.7, -745.0] |
| Procedimiento · básicos + entorno | 4473.8 | 4322.9–4664.1 | 4423.7 | 13.9 % | 891.4 | 65% | -972.1 [-1079.1, -876.7] |

Familia elegida por pliegue: 1: HGB (log), 2: HGB (log), 3: HGB (log), 4: HGB (log), 5: HGB (log)

### Procedimiento por fuente

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| century21 | 501 | 3635.0 | 3294.8–3993.8 | 11.6 % | 408.4 |
| migliorisi | 60 | 2839.6 | 2271.2–3557.6 | 11.5 % | 897.1 |
| mob | 1432 | 4098.6 | 3800.1–4397.9 | 12.2 % | -40.9 |
| zonaprop | 14845 | 3776.6 | 3625.9–3943.6 | 11.1 % | 37.8 |

### Procedimiento por barrio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| Almagro | 845 | 2412.2 | 2236.9–2617.1 | 9.7 % | 132.1 |
| Balvanera | 592 | 2604.2 | 2291.3–2978.3 | 10.6 % | 210.1 |
| Barracas | 251 | 3576.6 | 2776.6–4772.2 | 11.9 % | -310.1 |
| Belgrano | 1196 | 4362.2 | 4041.4–4690.7 | 12.5 % | -73.6 |
| Boedo | 197 | 2083.2 | 1787.7–2442.9 | 9.1 % | 93.5 |
| Caballito | 1172 | 2624.6 | 2440.3–2828.1 | 9.4 % | 35.6 |
| Chacarita | 186 | 3010.8 | 2605.6–3494.9 | 10.7 % | -258.6 |
| Coghlan | 175 | 3105.8 | 2280.5–4273.9 | 8.5 % | 135.6 |
| Colegiales | 468 | 4409.3 | 3713.6–5139.8 | 11.8 % | 7.4 |
| Constitución | 135 | 2245.9 | 1868.6–2633.5 | 11.0 % | 317.0 |
| Flores | 572 | 2160.0 | 1967.9–2349.8 | 9.4 % | -14.6 |
| Floresta | 194 | 1793.9 | 1549.3–2077.0 | 8.4 % | 37.1 |
| La Boca | 85 | 3153.7 | 1678.0–5378.1 | 10.1 % | 464.0 |
| La Paternal | 118 | 3005.0 | 2410.1–3691.5 | 12.5 % | 513.3 |
| Liniers | 159 | 2362.8 | 1951.1–2884.7 | 10.0 % | 127.2 |
| Mataderos | 94 | 2386.2 | 1927.3–2942.0 | 10.6 % | 203.2 |
| Monte Castro | 107 | 1904.4 | 1571.9–2261.6 | 7.9 % | 102.5 |
| Montserrat | 367 | 3635.7 | 3060.4–4228.7 | 10.9 % | 66.0 |
| Núñez | 802 | 4344.1 | 3964.2–4706.5 | 12.4 % | -214.9 |
| Palermo | 1353 | 5049.7 | 4665.1–5475.2 | 13.7 % | 24.6 |
| Parque Avellaneda | 60 | 1795.8 | 1383.0–2207.8 | 8.2 % | 562.6 |
| Parque Chacabuco | 179 | 2147.1 | 1743.6–2626.7 | 8.5 % | -177.2 |
| Parque Chas | 112 | 2406.4 | 2040.9–2857.4 | 8.7 % | 45.1 |
| Parque Patricios | 143 | 1997.2 | 1695.9–2290.7 | 8.8 % | -234.7 |
| Puerto Madero | 981 | 10768.5 | 9552.8–12242.1 | 17.5 % | 692.1 |
| Recoleta | 1157 | 4837.0 | 4436.6–5261.6 | 14.0 % | -28.7 |
| Retiro | 474 | 5036.2 | 4435.9–5787.6 | 15.7 % | -80.9 |
| Saavedra | 300 | 2866.7 | 2510.7–3259.8 | 9.5 % | 87.9 |
| San Cristóbal | 249 | 2249.8 | 1930.8–2611.7 | 9.3 % | -85.8 |
| San Nicolás | 467 | 3189.3 | 2695.5–3907.0 | 12.8 % | 59.2 |
| San Telmo | 362 | 3132.9 | 2718.4–3610.9 | 11.3 % | 297.0 |
| Villa Crespo | 673 | 3023.0 | 2711.5–3361.8 | 11.0 % | -162.7 |
| Villa Devoto | 384 | 3680.6 | 3083.2–4362.1 | 12.0 % | 293.2 |
| Villa General Mitre | 72 | 1722.1 | 1379.6–2205.9 | 7.0 % | 263.8 |
| Villa Lugano | 110 | 1934.2 | 1537.3–2416.5 | 8.7 % | -50.4 |
| Villa Luro | 169 | 2934.9 | 2405.2–3592.0 | 10.8 % | 251.9 |
| Villa Ortúzar | 149 | 3250.1 | 2680.4–3948.2 | 11.3 % | 100.4 |
| Villa Pueyrredón | 214 | 2085.4 | 1851.5–2346.8 | 8.8 % | 132.1 |
| Villa Santa Rita | 116 | 2126.3 | 1752.1–2545.4 | 8.4 % | -43.6 |
| Villa Urquiza | 917 | 2631.2 | 2448.2–2831.8 | 9.4 % | 4.2 |
| Villa del Parque | 317 | 2347.8 | 2076.0–2625.1 | 10.1 % | 114.8 |
| Vélez Sarsfield | 71 | 2035.3 | 1648.8–2393.4 | 10.9 % | 28.5 |

### Procedimiento por tercil estimacion

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| alto | 5621 | 6434.4 | 6118.7–6775.8 | 14.2 % | 137.3 |
| bajo | 5621 | 2189.1 | 2126.6–2255.2 | 10.1 % | -11.3 |
| medio | 5621 | 2764.1 | 2680.1–2844.0 | 10.2 % | 83.0 |

### Procedimiento por origen

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| importacion | 275 | 3796.0 | 3289.6–4311.0 | 13.1 % | 172.9 |
| incremental | 2093 | 3174.8 | 2977.5–3376.2 | 11.0 % | 13.1 |
| stock | 14495 | 3885.5 | 3741.9–4049.8 | 11.3 % | 42.3 |

### Procedimiento por campos

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| con antigüedad | 13338 | 3578.6 | 3438.8–3728.5 | 10.9 % | 47.8 |
| sin antigüedad | 3525 | 4618.0 | 4356.8–4902.4 | 12.4 % | -19.5 |

### Procedimiento por edificio

| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |
|---|---|---|---|---|---|
| emprendimiento (3+ avisos en el edificio) | 3157 | 5541.5 | 5070.5–6173.7 | 13.2 % | -19.5 |
| sin pin exacto | 951 | 3612.6 | 3330.2–3893.7 | 11.9 % | 235.5 |
| unidad suelta | 12755 | 3377.4 | 3291.2–3472.0 | 10.8 % | 40.1 |

## Prueba hacia adelante (confirmatoria)

Entrena con 4248 avisos vistos antes del 2026-11-29 y prueba con 974 avisos nuevos en el mercado desde esa fecha (familia elegida: HGB (USD/m², pérdida absoluta)).

- Procedimiento: MAE 3571.6 [3234.6, 3983.7], sesgo mediano 102.2
- Comparables: MAE 4704.1
- ΔMAE: -1132.5 [-1366.5, -918.9]
- Avisos nuevos con p menor 0.05 (calibración `cv`): 7.1% [5.7%, 8.9%] (esperado 5%; la alerta daría más falsas gangas que las prometidas)
- Avisos nuevos con p menor 0.10 (calibración `cv`): 12.0% [10.1%, 14.2%] (esperado 10%; la alerta daría más falsas gangas que las prometidas)
- Avisos nuevos con p menor 0.05 (calibración `reciente`): 5.6% [4.3%, 7.2%] (esperado 5%)
- Avisos nuevos con p menor 0.10 (calibración `reciente`): 8.9% [7.3%, 10.9%] (esperado 10%)
- Calibración de la alerta elegida: `reciente`

### Remedios para la deriva

Elegidos con una validación interna anterior al corte (2026-11-19, 774 avisos nuevos): vida media sin pesos; sesgo log reciente -0.0026.

| Remedio | MAE | Sesgo mediano | ΔMAE vs procedimiento | ¿Entra? |
|---|---|---|---|---|
| Pesos por recencia | 3571.6 | 102.2 | 0.0 [0.0, 0.0] | no |
| Corrección de sesgo reciente | 3571.6 | 48.3 | -0.0 [-3.7, 3.8] | no |

### Rangos P10–P90 (CQR)

Calibración elegida: cv (dentro de ±5% por cola).

| Calibración | Por debajo | Por encima | Ancho relativo mediano |
|---|---|---|---|
| sin_conformalizar | 16.6% [14.4%, 19.1%] | 15.7% [13.6%, 18.1%] | 37% |
| cv | 12.9% [11.0%, 15.2%] | 10.5% [8.7%, 12.6%] | 46% |
| reciente | 10.9% [9.1%, 13.0%] | 8.6% [7.0%, 10.6%] | 50% |
| cv · emprendimiento (3+ avisos en el edificio) | 6.8% [3.5%, 12.9%] | 6.8% [3.5%, 12.9%] | 48% |
| cv · sin pin exacto | 20.4% [11.8%, 32.9%] | 13.0% [6.4%, 24.4%] | 45% |
| cv · unidad suelta | 13.3% [11.1%, 15.9%] | 10.8% [8.9%, 13.2%] | 45% |

## Sensibilidad espacial

Misma configuración (HGB (log)): MAE 3806.2 con pliegues por grupo y 3999.1 con pliegues por celda de ~1 km (optimismo 192.9 ARS/m² por mes).
