# Calidad de datos · venta

Generado 2026-12-11T21:41:09+00:00. 7834 avisos.

## Reglas duras

- el mismo id aparece más de una vez: **0**
- moneda que no corresponde a la operación: **0**
- precio fuera del rango del importador: **0**
- superficie cubierta fuera del rango del importador: **0**
- ambientes fuera del rango del importador: **0**
- fecha de captura ilegible o posterior a hoy: **0**
- coordenadas fuera del rectángulo de CABA: **0**

## Reglas blandas

- superficie total menor que la cubierta: **0**
- USD/m² fuera del rango del importador (solo venta): **0**
- pin a más de 500 m de su barrio: **190**
- pin con precisión peor que 150 m (según sus decimales): **406**
- el mismo punto exacto en 5 o más avisos: **1292**

| Regla | total_menor_cubierta | precio_m2_fuera_de_rango | pin_fuera_del_barrio | pin_impreciso | pin_compartido |
|---|---|---|---|---|---|
| century21 | 0 | 0 | 74 | 393 | 916 |
| clarin | 0 | 0 | 0 | 0 | 0 |
| migliorisi | 0 | 0 | 0 | 0 | 0 |
| remax | 0 | 0 | 10 | 0 | 90 |
| zonaprop | 0 | 0 | 106 | 13 | 286 |

## Precisión del pin (según los decimales publicados)

| Fuente | ≤ 2 m | ≤ 15 m | ≤ 150 m | ≤ 1,5 km | > 1,5 km | sin pin |
|---|---|---|---|---|---|---|
| century21 | 1081 | 17 | 1620 | 328 | 65 | 6 |
| clarin | 0 | 0 | 0 | 0 | 0 | 18 |
| migliorisi | 0 | 0 | 0 | 0 | 0 | 424 |
| remax | 913 | 3 | 0 | 0 | 0 | 1 |
| zonaprop | 3289 | 14 | 22 | 7 | 6 | 20 |

## Faltantes por fuente (%)

| Fuente | total_area_m2 | latitude | expenses | age_years | garages |
|---|---|---|---|---|---|
| century21 | 4.2 | 0.2 | 100 | 24.9 | 56.7 |
| clarin | 100 | 100 | 22.2 | 100 | 100 |
| migliorisi | 0 | 100 | 100 | 1.2 | 100 |
| remax | 0 | 0.1 | 100 | 100 | 100 |
| zonaprop | 0.2 | 0.6 | 29 | 5.8 | 6.3 |
