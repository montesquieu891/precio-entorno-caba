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

## Venta · modelo `420c822a07bdabcc`, generado el 15/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados. 48 barrios. Ancho relativo mediano del IC 95 %: 16,1 %. Peso del barrio frente a la media de CABA: entre 0,87 y 0,99 (mediana 0,97).

| Barrio | Índice (USD/m²) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Villa Soldati | 1.037 | 888–1.211 | 66 | 972 | 0,91 |
| Villa Lugano | 1.091 | 969–1.228 | 94 | 1.055 | 0,95 |
| Nueva Pompeya | 1.188 | 1.065–1.324 | 80 | 1.160 | 0,95 |
| La Boca | 1.322 | 1.188–1.471 | 89 | 1.299 | 0,96 |
| Constitución | 1.328 | 1.237–1.425 | 149 | 1.318 | 0,98 |
| Villa Riachuelo | 1.355 | 1.127–1.629 | 33 | 1.282 | 0,87 |
| Parque Avellaneda | 1.475 | 1.345–1.617 | 77 | 1.461 | 0,97 |
| Liniers | 1.493 | 1.324–1.685 | 87 | 1.470 | 0,94 |
| Mataderos | 1.528 | 1.387–1.683 | 100 | 1.514 | 0,96 |
| Parque Patricios | 1.558 | 1.403–1.731 | 85 | 1.543 | 0,96 |
| Versalles | 1.584 | 1.447–1.734 | 70 | 1.573 | 0,97 |
| Floresta | 1.595 | 1.483–1.716 | 107 | 1.588 | 0,98 |
| Barracas | 1.610 | 1.464–1.771 | 127 | 1.599 | 0,96 |
| Vélez Sarsfield | 1.624 | 1.507–1.749 | 89 | 1.617 | 0,98 |
| San Cristóbal | 1.646 | 1.530–1.771 | 121 | 1.640 | 0,98 |
| Balvanera | 1.664 | 1.541–1.798 | 290 | 1.658 | 0,98 |
| San Nicolás | 1.704 | 1.571–1.848 | 171 | 1.697 | 0,97 |
| Montserrat | 1.708 | 1.597–1.827 | 148 | 1.704 | 0,98 |
| Flores | 1.724 | 1.624–1.829 | 252 | 1.721 | 0,99 |
| Boedo | 1.729 | 1.616–1.849 | 120 | 1.725 | 0,98 |
| Villa General Mitre | 1.769 | 1.655–1.891 | 91 | 1.766 | 0,98 |
| La Paternal | 1.786 | 1.622–1.968 | 87 | 1.780 | 0,96 |
| Parque Chacabuco | 1.801 | 1.623–1.999 | 100 | 1.795 | 0,96 |
| San Telmo | 1.802 | 1.646–1.973 | 136 | 1.797 | 0,97 |
| Villa Santa Rita | 1.820 | 1.680–1.973 | 102 | 1.817 | 0,97 |
| Villa Real | 1.836 | 1.672–2.015 | 63 | 1.831 | 0,97 |
| Monte Castro | 1.864 | 1.719–2.021 | 108 | 1.861 | 0,97 |
| Agronomía | 1.926 | 1.788–2.074 | 87 | 1.925 | 0,98 |
| Villa Luro | 1.956 | 1.785–2.143 | 102 | 1.955 | 0,97 |
| Almagro | 2.016 | 1.888–2.152 | 340 | 2.017 | 0,98 |
| Villa del Parque | 2.084 | 1.938–2.241 | 208 | 2.086 | 0,98 |
| Villa Pueyrredón | 2.115 | 1.952–2.291 | 95 | 2.119 | 0,97 |
| Villa Crespo | 2.129 | 2.036–2.226 | 439 | 2.130 | 0,99 |
| Caballito | 2.142 | 2.036–2.252 | 504 | 2.144 | 0,99 |
| Parque Chas | 2.142 | 1.976–2.322 | 86 | 2.147 | 0,97 |
| Villa Ortúzar | 2.178 | 2.014–2.354 | 117 | 2.183 | 0,98 |
| Chacarita | 2.199 | 2.024–2.388 | 100 | 2.206 | 0,97 |
| Villa Devoto | 2.266 | 2.120–2.421 | 184 | 2.271 | 0,98 |
| Saavedra | 2.378 | 2.218–2.549 | 159 | 2.387 | 0,98 |
| Villa Urquiza | 2.382 | 2.217–2.558 | 301 | 2.391 | 0,98 |
| Coghlan | 2.385 | 2.244–2.534 | 105 | 2.391 | 0,99 |
| Colegiales | 2.500 | 2.318–2.696 | 136 | 2.513 | 0,98 |
| Retiro | 2.667 | 2.421–2.936 | 107 | 2.697 | 0,96 |
| Belgrano | 2.689 | 2.480–2.917 | 307 | 2.712 | 0,97 |
| Recoleta | 2.775 | 2.583–2.980 | 310 | 2.794 | 0,98 |
| Núñez | 2.854 | 2.664–3.058 | 221 | 2.874 | 0,98 |
| Palermo | 2.878 | 2.712–3.055 | 693 | 2.894 | 0,99 |
| Puerto Madero | 3.008 | 2.498–3.622 | 92 | 3.210 | 0,87 |

## Alquiler · modelo `3691470ae6611f31`, generado el 15/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados, sin amueblar ni temporaria, con las expensas por m² medianas, publicada en pesos. 48 barrios. Ancho relativo mediano del IC 95 %: 11,5 %. Peso del barrio frente a la media de CABA: entre 0,63 y 0,92 (mediana 0,85).

| Barrio | Índice (ARS/m² por mes) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Constitución | 13.943 | 13.135–14.800 | 127 | 13.623 | 0,84 |
| La Boca | 14.311 | 13.713–14.935 | 69 | 14.189 | 0,92 |
| Villa Lugano | 14.481 | 13.589–15.432 | 110 | 14.213 | 0,82 |
| Nueva Pompeya | 14.482 | 13.413–15.636 | 28 | 14.051 | 0,74 |
| Vélez Sarsfield | 14.595 | 13.811–15.424 | 71 | 14.420 | 0,86 |
| Floresta | 14.782 | 13.969–15.642 | 195 | 14.624 | 0,86 |
| Parque Avellaneda | 14.828 | 14.022–15.681 | 59 | 14.682 | 0,86 |
| San Cristóbal | 14.854 | 14.163–15.580 | 243 | 14.755 | 0,90 |
| Parque Patricios | 14.878 | 13.989–15.823 | 140 | 14.704 | 0,83 |
| Mataderos | 14.923 | 14.245–15.633 | 93 | 14.836 | 0,90 |
| Liniers | 15.020 | 14.292–15.785 | 152 | 14.931 | 0,89 |
| La Paternal | 15.112 | 14.316–15.952 | 110 | 15.017 | 0,87 |
| Villa Soldati | 15.146 | 14.278–16.066 | 10 | 15.036 | 0,84 |
| Balvanera | 15.285 | 14.485–16.129 | 534 | 15.216 | 0,87 |
| Villa Luro | 15.299 | 14.459–16.187 | 148 | 15.224 | 0,86 |
| Villa Santa Rita | 15.345 | 14.689–16.030 | 110 | 15.307 | 0,91 |
| Villa General Mitre | 15.349 | 14.715–16.010 | 72 | 15.314 | 0,92 |
| Montserrat | 15.354 | 14.469–16.293 | 274 | 15.280 | 0,84 |
| Monte Castro | 15.399 | 14.666–16.169 | 106 | 15.357 | 0,89 |
| San Telmo | 15.427 | 14.532–16.377 | 278 | 15.365 | 0,84 |
| Barracas | 15.527 | 14.635–16.473 | 220 | 15.485 | 0,84 |
| Flores | 15.532 | 14.706–16.404 | 547 | 15.498 | 0,87 |
| Villa Real | 15.534 | 14.611–16.515 | 7 | 15.490 | 0,83 |
| Villa del Parque | 15.712 | 14.935–16.529 | 309 | 15.706 | 0,89 |
| Boedo | 15.784 | 14.871–16.754 | 189 | 15.790 | 0,84 |
| San Nicolás | 15.788 | 14.903–16.724 | 384 | 15.793 | 0,85 |
| Almagro | 15.791 | 14.810–16.837 | 771 | 15.799 | 0,81 |
| Agronomía | 15.992 | 15.163–16.867 | 27 | 16.027 | 0,87 |
| Versalles | 16.153 | 15.184–17.184 | 29 | 16.237 | 0,83 |
| Caballito | 16.253 | 15.342–17.218 | 1090 | 16.342 | 0,85 |
| Parque Chacabuco | 16.282 | 15.532–17.068 | 175 | 16.341 | 0,90 |
| Villa Devoto | 16.291 | 15.164–17.502 | 335 | 16.456 | 0,77 |
| Parque Chas | 16.430 | 15.541–17.371 | 100 | 16.542 | 0,86 |
| Villa Crespo | 16.442 | 15.621–17.306 | 581 | 16.536 | 0,88 |
| Villa Pueyrredón | 16.467 | 15.664–17.311 | 205 | 16.559 | 0,89 |
| Villa Urquiza | 16.607 | 15.626–17.649 | 847 | 16.783 | 0,83 |
| Villa Ortúzar | 16.665 | 15.649–17.747 | 124 | 16.869 | 0,82 |
| Chacarita | 16.715 | 15.894–17.579 | 156 | 16.843 | 0,89 |
| Villa Riachuelo | 16.743 | 15.291–18.333 | 18 | 17.350 | 0,63 |
| Recoleta | 16.833 | 15.717–18.028 | 700 | 17.134 | 0,79 |
| Saavedra | 17.045 | 16.076–18.072 | 257 | 17.290 | 0,85 |
| Coghlan | 17.087 | 16.329–17.881 | 151 | 17.229 | 0,91 |
| Retiro | 17.292 | 15.978–18.715 | 229 | 17.931 | 0,72 |
| Belgrano | 17.342 | 16.141–18.632 | 828 | 17.850 | 0,77 |
| Colegiales | 17.397 | 16.439–18.411 | 351 | 17.690 | 0,86 |
| Palermo | 17.817 | 16.666–19.046 | 759 | 18.373 | 0,80 |
| Núñez | 18.391 | 17.167–19.702 | 524 | 19.177 | 0,79 |
| Puerto Madero | 18.912 | 17.493–20.447 | 26 | 20.256 | 0,73 |
