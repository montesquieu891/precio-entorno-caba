# Tarjeta del índice por barrio

> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la evaluación. No se edita a mano: se regenera después de cada reentrenamiento.

## Qué es

- Cuánto espera el modelo, por m², para **la misma unidad estándar** puesta en la ubicación de cada aviso vigente del barrio. La mediana cruda mezcla tamaños y antigüedades; el índice compara lo mismo en todos los barrios.
- Media geométrica sobre los avisos del barrio. La varianza suma la de las ubicaciones (bootstrap por edificio) y la del modelo (desvío entre 50 reajustes con remuestreo por bloques).
- Contracción empírica de Bayes hacia la media de CABA: el peso del barrio es τ²/(τ²+v). Un barrio con pocos avisos se acerca al promedio, y su IC lo dice.
- Lo calcula `precio_entorno.valuaciones` en cada captura; la web lo muestra en la comparación de barrios.

## Uso previsto y límites

- Comparar ubicaciones, no tasar: es un precio de publicación esperado.
- Describe a los avisos vigentes: un barrio con pocos avisos, o concentrados en una zona, queda descrito por esa zona.
- En alquiler se calcula solo sobre los avisos publicados en pesos y se muestra solo en búsquedas en pesos: el segmento en dólares es otro mercado.

## Venta · modelo `420c822a07bdabcc`, generado el 12/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados. 48 barrios. Ancho relativo mediano del IC 95 %: 16,1 %. Peso del barrio frente a la media de CABA: entre 0,87 y 0,99 (mediana 0,97).

| Barrio | Índice (USD/m²) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Villa Soldati | 1.038 | 888–1.214 | 65 | 972 | 0,91 |
| Villa Lugano | 1.091 | 969–1.228 | 93 | 1.055 | 0,95 |
| Nueva Pompeya | 1.188 | 1.065–1.326 | 80 | 1.160 | 0,95 |
| La Boca | 1.324 | 1.190–1.473 | 89 | 1.300 | 0,96 |
| Constitución | 1.328 | 1.237–1.426 | 148 | 1.318 | 0,98 |
| Villa Riachuelo | 1.355 | 1.127–1.629 | 33 | 1.282 | 0,87 |
| Parque Avellaneda | 1.480 | 1.349–1.623 | 76 | 1.466 | 0,97 |
| Liniers | 1.494 | 1.324–1.685 | 87 | 1.470 | 0,94 |
| Mataderos | 1.528 | 1.388–1.682 | 100 | 1.514 | 0,96 |
| Parque Patricios | 1.559 | 1.403–1.732 | 84 | 1.543 | 0,96 |
| Versalles | 1.584 | 1.446–1.735 | 70 | 1.573 | 0,97 |
| Floresta | 1.595 | 1.483–1.716 | 106 | 1.588 | 0,98 |
| Barracas | 1.607 | 1.460–1.768 | 127 | 1.595 | 0,96 |
| Vélez Sarsfield | 1.624 | 1.507–1.749 | 89 | 1.617 | 0,98 |
| San Cristóbal | 1.648 | 1.531–1.773 | 123 | 1.642 | 0,98 |
| Balvanera | 1.663 | 1.539–1.796 | 286 | 1.656 | 0,98 |
| San Nicolás | 1.704 | 1.571–1.847 | 173 | 1.697 | 0,97 |
| Montserrat | 1.708 | 1.597–1.827 | 149 | 1.704 | 0,98 |
| Flores | 1.725 | 1.626–1.830 | 250 | 1.722 | 0,99 |
| Boedo | 1.728 | 1.615–1.849 | 119 | 1.724 | 0,98 |
| Villa General Mitre | 1.769 | 1.655–1.891 | 92 | 1.766 | 0,98 |
| La Paternal | 1.788 | 1.623–1.969 | 89 | 1.781 | 0,96 |
| Parque Chacabuco | 1.802 | 1.623–1.999 | 100 | 1.795 | 0,96 |
| San Telmo | 1.802 | 1.646–1.973 | 136 | 1.797 | 0,97 |
| Villa Santa Rita | 1.820 | 1.680–1.973 | 101 | 1.817 | 0,97 |
| Villa Real | 1.835 | 1.672–2.015 | 64 | 1.831 | 0,97 |
| Monte Castro | 1.864 | 1.719–2.022 | 110 | 1.862 | 0,97 |
| Agronomía | 1.926 | 1.788–2.074 | 87 | 1.925 | 0,98 |
| Villa Luro | 1.956 | 1.785–2.143 | 102 | 1.955 | 0,97 |
| Almagro | 2.018 | 1.890–2.155 | 359 | 2.019 | 0,98 |
| Villa del Parque | 2.082 | 1.936–2.239 | 208 | 2.085 | 0,98 |
| Villa Pueyrredón | 2.116 | 1.954–2.292 | 96 | 2.120 | 0,97 |
| Villa Crespo | 2.127 | 2.035–2.224 | 464 | 2.128 | 0,99 |
| Caballito | 2.141 | 2.036–2.252 | 511 | 2.143 | 0,99 |
| Parque Chas | 2.142 | 1.976–2.322 | 86 | 2.147 | 0,97 |
| Villa Ortúzar | 2.178 | 2.014–2.354 | 117 | 2.183 | 0,98 |
| Chacarita | 2.200 | 2.025–2.389 | 101 | 2.207 | 0,97 |
| Villa Devoto | 2.266 | 2.120–2.421 | 183 | 2.271 | 0,98 |
| Saavedra | 2.378 | 2.219–2.549 | 161 | 2.387 | 0,98 |
| Villa Urquiza | 2.381 | 2.217–2.558 | 303 | 2.391 | 0,98 |
| Coghlan | 2.386 | 2.245–2.536 | 107 | 2.393 | 0,99 |
| Colegiales | 2.499 | 2.318–2.695 | 138 | 2.513 | 0,98 |
| Retiro | 2.659 | 2.414–2.929 | 112 | 2.689 | 0,96 |
| Belgrano | 2.687 | 2.478–2.915 | 312 | 2.710 | 0,97 |
| Recoleta | 2.767 | 2.576–2.971 | 324 | 2.786 | 0,98 |
| Núñez | 2.854 | 2.664–3.058 | 220 | 2.874 | 0,98 |
| Palermo | 2.876 | 2.710–3.053 | 712 | 2.891 | 0,99 |
| Puerto Madero | 3.007 | 2.498–3.621 | 92 | 3.210 | 0,87 |

## Alquiler · modelo `bf5b96add3a63e56`, generado el 12/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados, publicada en pesos. 48 barrios. Ancho relativo mediano del IC 95 %: 11,3 %. Peso del barrio frente a la media de CABA: entre 0,37 y 0,83 (mediana 0,76).

| Barrio | Índice (ARS/m² por mes) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Constitución | 14.560 | 13.802–15.360 | 97 | 14.133 | 0,78 |
| Nueva Pompeya | 14.990 | 14.024–16.022 | 28 | 14.408 | 0,66 |
| Floresta | 15.001 | 14.238–15.805 | 96 | 14.702 | 0,79 |
| Villa Lugano | 15.088 | 14.163–16.073 | 86 | 14.625 | 0,69 |
| La Boca | 15.272 | 14.407–16.190 | 66 | 14.961 | 0,74 |
| San Cristóbal | 15.341 | 14.610–16.108 | 102 | 15.157 | 0,82 |
| Vélez Sarsfield | 15.490 | 14.787–16.227 | 64 | 15.355 | 0,83 |
| La Paternal | 15.559 | 14.749–16.415 | 84 | 15.386 | 0,78 |
| Parque Avellaneda | 15.601 | 14.722–16.533 | 55 | 15.401 | 0,74 |
| Balvanera | 15.676 | 14.852–16.547 | 128 | 15.531 | 0,78 |
| Monte Castro | 15.684 | 14.823–16.594 | 79 | 15.523 | 0,76 |
| Parque Patricios | 15.689 | 14.743–16.696 | 99 | 15.482 | 0,70 |
| Mataderos | 15.858 | 15.105–16.648 | 80 | 15.784 | 0,82 |
| Boedo | 15.869 | 15.036–16.748 | 89 | 15.777 | 0,78 |
| Montserrat | 15.873 | 15.052–16.740 | 99 | 15.786 | 0,78 |
| Villa Santa Rita | 15.880 | 15.083–16.719 | 84 | 15.801 | 0,80 |
| Barracas | 15.908 | 14.958–16.918 | 108 | 15.793 | 0,71 |
| Villa General Mitre | 15.910 | 15.107–16.756 | 65 | 15.838 | 0,80 |
| Liniers | 15.912 | 15.049–16.823 | 92 | 15.825 | 0,76 |
| Villa Soldati | 15.929 | 14.821–17.119 | 10 | 15.757 | 0,60 |
| San Nicolás | 15.941 | 15.085–16.846 | 118 | 15.865 | 0,77 |
| Villa Real | 16.098 | 15.146–17.110 | 4 | 16.061 | 0,72 |
| Villa Crespo | 16.168 | 15.097–17.314 | 169 | 16.153 | 0,64 |
| Flores | 16.283 | 15.393–17.223 | 115 | 16.311 | 0,76 |
| San Telmo | 16.284 | 15.371–17.251 | 110 | 16.315 | 0,75 |
| Agronomía | 16.319 | 15.439–17.248 | 27 | 16.357 | 0,77 |
| Recoleta | 16.341 | 15.329–17.420 | 177 | 16.409 | 0,69 |
| Villa del Parque | 16.374 | 15.552–17.240 | 116 | 16.421 | 0,80 |
| Versalles | 16.393 | 15.473–17.367 | 28 | 16.462 | 0,74 |
| Almagro | 16.407 | 15.487–17.383 | 161 | 16.481 | 0,74 |
| Parque Chacabuco | 16.459 | 15.630–17.333 | 94 | 16.528 | 0,80 |
| Villa Devoto | 16.529 | 15.467–17.664 | 119 | 16.702 | 0,66 |
| Caballito | 16.531 | 15.604–17.513 | 229 | 16.648 | 0,74 |
| Villa Luro | 16.621 | 15.764–17.524 | 84 | 16.739 | 0,79 |
| Villa Riachuelo | 16.669 | 15.224–18.250 | 16 | 17.502 | 0,37 |
| Retiro | 16.708 | 15.580–17.917 | 64 | 17.022 | 0,63 |
| Belgrano | 16.732 | 15.533–18.023 | 173 | 17.137 | 0,58 |
| Parque Chas | 16.742 | 15.870–17.662 | 81 | 16.899 | 0,78 |
| Villa Pueyrredón | 16.927 | 16.153–17.738 | 101 | 17.079 | 0,83 |
| Palermo | 16.965 | 15.801–18.215 | 201 | 17.470 | 0,61 |
| Villa Ortúzar | 17.042 | 15.987–18.166 | 88 | 17.441 | 0,69 |
| Chacarita | 17.083 | 16.162–18.055 | 94 | 17.364 | 0,77 |
| Saavedra | 17.328 | 16.401–18.308 | 109 | 17.684 | 0,77 |
| Villa Urquiza | 17.339 | 16.387–18.347 | 176 | 17.726 | 0,76 |
| Puerto Madero | 17.411 | 15.955–18.999 | 6 | 19.264 | 0,42 |
| Colegiales | 17.445 | 16.386–18.573 | 109 | 18.011 | 0,70 |
| Coghlan | 17.536 | 16.629–18.492 | 92 | 17.923 | 0,79 |
| Núñez | 18.747 | 17.636–19.928 | 124 | 19.874 | 0,71 |
