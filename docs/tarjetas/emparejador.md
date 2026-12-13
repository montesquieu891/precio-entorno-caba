# Tarjeta del emparejador de duplicados

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué es

- Decide si dos avisos son **el mismo inmueble** publicado en dos fuentes, o dos veces en la misma. Es una regresión logística sobre variables del par (estandarizadas, con indicador de faltantes): diferencia de superficie, de precio y de expensas, distancia entre pines, coincidencia de ambientes, cocheras y rasgos.
- Umbral de decisión 0,897, elegido para una precisión de al menos 0,95. Los grupos salen por componentes conexas, con un control de encadenamiento: la superficie y el precio dentro de un grupo no pueden dispersarse de más.
- Lo usan los grupos de la validación cruzada (un inmueble nunca queda a los dos lados), la deduplicación de alertas y los conteos por barrio. Solo venta: en alquiler no hay etiquetas.

## Datos

- 169.766 pares candidatos tras el bloqueo (mismo barrio, ambientes ±1 y cubierta ±15 %).
- 288 pares etiquetados (104 «mismo inmueble»): 173 por persona, 115 por regla. La muestra es estratificada por probabilidad, con pesos de diseño.

## Desempeño (fuera de pliegue, ponderado por el diseño)

| | Precisión [IC 95 %] | Recall [IC 95 %] |
|---|---|---|
| Emparejador | 0,967 [0,883–1,000] | 0,280 [0,204–0,379] |
| Regla anterior | 0,930 [0,829–1,000] | 0,211 [0,135–0,301] |

Diferencia emparejador − regla (IC 95 %): precisión [0,000–0,104], recall [−0,018; 0,162].

Las etiquetas puestas por regla se auditaron a ciegas: una persona coincidió en 16 de 17 (94,1 %, IC 73,0–99,0 %).

## Coeficientes estandarizados

| Variable | Coeficiente |
|---|---|
| `dif_precio_log` | −2,845 |
| `dif_cubierta` | −1,538 |
| `distancia_log` | −1,344 |
| `dif_total` | −1,339 |
| `pines_precisos` | 0,457 |
| `misma_cocheras` | 0,408 |
| `dif_expensas` | −0,405 |
| `rasgos_coinciden` | 0,154 |
| `misma_fuente` | −0,143 |
| `misma_ambientes` | −0,030 |
| `dif_edad` | 0,012 |

## Uso previsto y límites

- Es conservador a propósito: prefiere dejar dos copias separadas antes que juntar dos inmuebles distintos. Con un recall bajo, los conteos por barrio todavía pueden contar dos veces algunos inmuebles.
- La precisión se vigila en cada ciclo con las etiquetas posteriores al ajuste (`entrenamiento.ciclo`, monitor «entidades»).
- Se guardan solo los ids del par y la etiqueta; nunca contactos ni textos de los avisos.

## Cómo reproducirlo

```
python -m entrenamiento.entidades
```

Informe completo: [`reports/datos/entidades.md`](../../reports/datos/entidades.md).
