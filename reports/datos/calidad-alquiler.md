# Calidad de datos · alquiler

Generado 2026-12-13T00:20:31+00:00. 5680 avisos.

## Reglas duras

- el mismo id aparece más de una vez: **0**
- moneda que no corresponde a la operación: **0**
- precio fuera del rango del importador: **0**
- superficie cubierta fuera del rango del importador: **0**
- ambientes fuera del rango del importador: **0**
- fecha de captura ilegible o posterior a hoy: **0**
- coordenadas fuera del rectángulo de CABA: **0**

## Reglas blandas

- superficie total menor que la cubierta: **0** (+0 desde el informe anterior)
- USD/m² fuera del rango del importador (solo venta): **0** (+0 desde el informe anterior)
- pin a más de 500 m de su barrio: **131** (+0 desde el informe anterior)
- pin con precisión peor que 150 m (según sus decimales): **30** (+0 desde el informe anterior)
- el mismo punto exacto en 5 o más avisos: **144** (+0 desde el informe anterior)

| Regla | total_menor_cubierta | precio_m2_fuera_de_rango | pin_fuera_del_barrio | pin_impreciso | pin_compartido |
|---|---|---|---|---|---|
| century21 | 0 | 0 | 5 | 28 | 1 |
| migliorisi | 0 | 0 | 0 | 0 | 0 |
| mob | 0 | 0 | 22 | 0 | 51 |
| remax | 0 | 0 | 0 | 0 | 0 |
| zonaprop | 0 | 0 | 104 | 2 | 92 |

## Precisión del pin (según los decimales publicados)

| Fuente | ≤ 2 m | ≤ 15 m | ≤ 150 m | ≤ 1,5 km | > 1,5 km | sin pin |
|---|---|---|---|---|---|---|
| century21 | 272 | 5 | 157 | 22 | 6 | 6 |
| migliorisi | 0 | 0 | 0 | 0 | 0 | 59 |
| mob | 1214 | 2 | 0 | 0 | 0 | 100 |
| remax | 25 | 0 | 0 | 0 | 0 | 0 |
| zonaprop | 3641 | 9 | 10 | 2 | 0 | 150 |

## Faltantes por fuente (%)

| Fuente | total_area_m2 | latitude | expenses | age_years | garages |
|---|---|---|---|---|---|
| century21 | 7.9 | 1.3 | 100 | 79.9 | 75.9 |
| migliorisi | 0 | 100 | 98.3 | 76.3 | 100 |
| mob | 100 | 7.6 | 12.6 | 100 | 100 |
| remax | 0 | 0 | 28 | 100 | 100 |
| zonaprop | 0.4 | 3.9 | 11.5 | 3.4 | 29.1 |
