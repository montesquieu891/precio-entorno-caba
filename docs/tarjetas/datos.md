# Tarjeta de los datos

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué son

- Avisos vigentes de departamentos en CABA, de un catálogo con acceso autorizado (Zonaprop, Century 21, RE/MAX, Migliorisi, Mob, Clarín), en dos bases: venta y alquiler. Son **precios de publicación**, no de cierre.
- Una fila por aviso con el precio y la moneda de su **primera vista**: un aviso que sigue publicado semanas suele estar caro (sesgo de supervivencia).
- Contexto (no son variables de precio): puntos de interés de OpenStreetMap y BA Data. Los delitos registrados del Mapa del Delito se muestran aparte, con su período y unidad geográfica.
- Privacidad: nunca se guardan contactos de anunciantes ni el texto de las descripciones; de la descripción quedan solo indicadores (balcón, amenities, ajuste del contrato, etc.).

## Venta (7.834 avisos)

- 7.834 avisos y 6.124 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 07/12/2026; primera vista por mes: 11/2026 4.516, 12/2026 3.318.
- Fuentes: zonaprop 3.358, century21 3.117, remax 917, migliorisi 424, clarin 18.
- Origen: stock 3.630, importacion 3.376, incremental 828 («incremental» = nuevo en el mercado).
- Errores de carga fuera del ajuste: 242 (cubierta < 50 % de la total: 159; menos de 12 m² cubiertos por ambiente: 10; precio < USD 25.000: 59; cubierta > 2,5 veces la mediana de su barrio y ambientes: 16; USD/m² en el 1 % más bajo del barrio (solo revisar): 92). Un aviso puede cumplir más de una regla.
- Reglas duras que fallan: ninguna. Reglas blandas: total_menor_cubierta 0, precio_m2_fuera_de_rango 0, pin_fuera_del_barrio 190, pin_impreciso 406, pin_compartido 1292.

**Faltantes por fuente (%)**

| Fuente | `age_years` | `expenses` | `garages` | `latitude` | `total_area_m2` |
|---|---|---|---|---|---|
| century21 | 24,9 | 100,0 | 56,7 | 0,2 | 4,2 |
| clarin | 100,0 | 22,2 | 100,0 | 100,0 | 100,0 |
| migliorisi | 1,2 | 100,0 | 100,0 | 100,0 | 0,0 |
| remax | 100,0 | 100,0 | 100,0 | 0,1 | 0,0 |
| zonaprop | 5,8 | 29,0 | 6,3 | 0,6 | 0,2 |

**Precisión del pin por fuente (avisos)**

| Fuente | ≤ 2 m | ≤ 15 m | ≤ 150 m | ≤ 1,5 km | > 1,5 km | sin pin |
|---|---|---|---|---|---|---|
| century21 | 1.081 | 17 | 1.620 | 328 | 65 | 6 |
| clarin | 0 | 0 | 0 | 0 | 0 | 18 |
| migliorisi | 0 | 0 | 0 | 0 | 0 | 424 |
| remax | 913 | 3 | 0 | 0 | 0 | 1 |
| zonaprop | 3.289 | 14 | 22 | 7 | 6 | 20 |

## Alquiler (5.680 avisos)

- 5.680 avisos y 4.487 grupos (copias del mismo inmueble y unidades del mismo edificio). Ventana de 180 días hasta el 07/12/2026; primera vista por mes: 11/2026 4.305, 12/2026 1.375.
- Fuentes: zonaprop 3.812, mob 1.316, century21 468, migliorisi 59, remax 25.
- Origen: importacion 4.091, incremental 984, stock 605 («incremental» = nuevo en el mercado).
- Moneda publicada: ARS 4.605, USD 1.075.
- Errores de carga fuera del ajuste: 78 (cubierta < 50 % de la total: 37; menos de 12 m² cubiertos por ambiente: 13; precio < mínimo de la operación (USD 25.000 en venta; ARS 100.000 por mes en alquiler): 2; cubierta > 2,5 veces la mediana de su barrio y ambientes: 27; precio por m² en el 1 % más bajo del barrio (solo revisar): 77). Un aviso puede cumplir más de una regla.
- Reglas duras que fallan: ninguna. Reglas blandas: total_menor_cubierta 0, precio_m2_fuera_de_rango 0, pin_fuera_del_barrio 131, pin_impreciso 30, pin_compartido 144.

**Faltantes por fuente (%)**

| Fuente | `age_years` | `expenses` | `garages` | `latitude` | `total_area_m2` |
|---|---|---|---|---|---|
| century21 | 79,9 | 100,0 | 75,9 | 1,3 | 7,9 |
| migliorisi | 76,3 | 98,3 | 100,0 | 100,0 | 0,0 |
| mob | 100,0 | 12,6 | 100,0 | 7,6 | 100,0 |
| remax | 100,0 | 28,0 | 100,0 | 0,0 | 0,0 |
| zonaprop | 3,4 | 11,5 | 29,1 | 3,9 | 0,4 |

**Precisión del pin por fuente (avisos)**

| Fuente | ≤ 2 m | ≤ 15 m | ≤ 150 m | ≤ 1,5 km | > 1,5 km | sin pin |
|---|---|---|---|---|---|---|
| century21 | 272 | 5 | 157 | 22 | 6 | 6 |
| migliorisi | 0 | 0 | 0 | 0 | 0 | 59 |
| mob | 1.214 | 2 | 0 | 0 | 0 | 100 |
| remax | 25 | 0 | 0 | 0 | 0 | 0 |
| zonaprop | 3.641 | 9 | 10 | 2 | 0 | 150 |

## Sesgos conocidos

- **Stock contra nuevos.** Los barridos completos traen avisos publicados mucho antes de entrar a la base. Su «primera vista» no es su fecha de publicación: por eso la prueba hacia adelante usa solo avisos `incremental`.
- **Composición por fuente.** Cada fuente cubre barrios y segmentos distintos, y algunas no informan antigüedad, superficie total o pin. El error se informa por fuente en cada tarjeta.
- **Pines.** La precisión sale de los decimales publicados. Los pines redondeados o genéricos (el mismo punto en muchos avisos) se marcan; la calidad del pin es una variable del modelo.
- **Período corto.** Pocas semanas de avisos nuevos: en alquiler, la inflación mensual ya se nota en el sesgo hacia adelante.

## Reglas de exclusión

- **Reglas duras** (contrato de datos, `entrenamiento/contrato_datos.py`): id repetido, moneda inválida, precio, superficie o ambientes fuera de rango, captura ilegible o futura, coordenadas fuera de CABA. Si alguna falla, el dataset no se arma y el ciclo queda en error.
- **Errores de carga** (`entrada.LOAD_ERROR_RULES`, iguales en entrenamiento y servicio): cubierta menor a la mitad de la total, menos de 12 m² por ambiente, precio bajo el mínimo de la operación (USD 25.000 en venta; ARS 100.000 por mes en alquiler) y cubierta mayor a 2,5 veces la mediana de su barrio y ambientes. Esos avisos se miden pero no se ajustan, y no reciben lectura.
- Ventana móvil de 180 días.
