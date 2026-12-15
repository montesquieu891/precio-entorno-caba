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

## Venta · modelo `420c822a07bdabcc`, generado el 13/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados. 48 barrios. Ancho relativo mediano del IC 95 %: 16,1 %. Peso del barrio frente a la media de CABA: entre 0,87 y 0,99 (mediana 0,97).

| Barrio | Índice (USD/m²) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Villa Soldati | 1.037 | 888–1.211 | 65 | 972 | 0,91 |
| Villa Lugano | 1.091 | 969–1.228 | 93 | 1.055 | 0,95 |
| Nueva Pompeya | 1.186 | 1.067–1.318 | 80 | 1.160 | 0,96 |
| La Boca | 1.324 | 1.189–1.473 | 89 | 1.300 | 0,96 |
| Constitución | 1.329 | 1.238–1.426 | 150 | 1.319 | 0,98 |
| Villa Riachuelo | 1.355 | 1.127–1.629 | 33 | 1.282 | 0,87 |
| Parque Avellaneda | 1.475 | 1.345–1.616 | 77 | 1.461 | 0,97 |
| Liniers | 1.493 | 1.324–1.685 | 87 | 1.470 | 0,94 |
| Mataderos | 1.528 | 1.388–1.682 | 100 | 1.514 | 0,96 |
| Parque Patricios | 1.558 | 1.403–1.731 | 85 | 1.543 | 0,96 |
| Versalles | 1.584 | 1.447–1.733 | 70 | 1.573 | 0,97 |
| Floresta | 1.595 | 1.483–1.715 | 106 | 1.588 | 0,98 |
| Barracas | 1.607 | 1.461–1.767 | 128 | 1.596 | 0,96 |
| Vélez Sarsfield | 1.624 | 1.507–1.749 | 89 | 1.617 | 0,98 |
| San Cristóbal | 1.647 | 1.531–1.772 | 124 | 1.641 | 0,98 |
| Balvanera | 1.663 | 1.540–1.797 | 294 | 1.657 | 0,98 |
| San Nicolás | 1.704 | 1.571–1.848 | 175 | 1.698 | 0,97 |
| Montserrat | 1.708 | 1.597–1.826 | 150 | 1.704 | 0,98 |
| Flores | 1.725 | 1.626–1.830 | 254 | 1.722 | 0,99 |
| Boedo | 1.728 | 1.616–1.849 | 119 | 1.724 | 0,98 |
| Villa General Mitre | 1.769 | 1.655–1.891 | 92 | 1.766 | 0,98 |
| La Paternal | 1.787 | 1.623–1.969 | 89 | 1.781 | 0,96 |
| Parque Chacabuco | 1.802 | 1.623–2.000 | 100 | 1.795 | 0,96 |
| San Telmo | 1.802 | 1.646–1.973 | 136 | 1.797 | 0,97 |
| Villa Santa Rita | 1.820 | 1.680–1.973 | 102 | 1.817 | 0,97 |
| Villa Real | 1.835 | 1.672–2.015 | 64 | 1.831 | 0,97 |
| Monte Castro | 1.864 | 1.719–2.022 | 110 | 1.862 | 0,97 |
| Agronomía | 1.926 | 1.788–2.074 | 87 | 1.925 | 0,98 |
| Villa Luro | 1.956 | 1.785–2.143 | 102 | 1.955 | 0,97 |
| Almagro | 2.018 | 1.890–2.155 | 361 | 2.019 | 0,98 |
| Villa del Parque | 2.082 | 1.936–2.239 | 209 | 2.085 | 0,98 |
| Villa Pueyrredón | 2.116 | 1.953–2.292 | 96 | 2.120 | 0,97 |
| Villa Crespo | 2.127 | 2.035–2.224 | 468 | 2.129 | 0,99 |
| Caballito | 2.141 | 2.036–2.252 | 512 | 2.143 | 0,99 |
| Parque Chas | 2.142 | 1.976–2.322 | 86 | 2.147 | 0,97 |
| Villa Ortúzar | 2.178 | 2.014–2.354 | 117 | 2.183 | 0,98 |
| Chacarita | 2.200 | 2.025–2.389 | 101 | 2.207 | 0,97 |
| Villa Devoto | 2.266 | 2.120–2.421 | 184 | 2.271 | 0,98 |
| Saavedra | 2.378 | 2.219–2.549 | 161 | 2.387 | 0,98 |
| Villa Urquiza | 2.381 | 2.217–2.558 | 305 | 2.391 | 0,98 |
| Coghlan | 2.386 | 2.245–2.536 | 107 | 2.393 | 0,99 |
| Colegiales | 2.499 | 2.318–2.695 | 138 | 2.513 | 0,98 |
| Retiro | 2.659 | 2.415–2.928 | 112 | 2.689 | 0,96 |
| Belgrano | 2.688 | 2.478–2.915 | 313 | 2.710 | 0,97 |
| Recoleta | 2.763 | 2.573–2.967 | 329 | 2.782 | 0,98 |
| Núñez | 2.853 | 2.663–3.057 | 226 | 2.874 | 0,98 |
| Palermo | 2.875 | 2.709–3.052 | 720 | 2.891 | 0,99 |
| Puerto Madero | 3.007 | 2.497–3.621 | 92 | 3.210 | 0,87 |

## Alquiler · modelo `7eaefe17510c49a8`, generado el 14/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados, publicada en pesos. 48 barrios. Ancho relativo mediano del IC 95 %: 11,6 %. Peso del barrio frente a la media de CABA: entre 0,69 y 0,95 (mediana 0,89).

| Barrio | Índice (ARS/m² por mes) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Constitución | 14.223 | 13.366–15.136 | 127 | 13.961 | 0,87 |
| Nueva Pompeya | 14.555 | 13.432–15.773 | 28 | 14.151 | 0,79 |
| Villa Lugano | 14.710 | 13.725–15.765 | 110 | 14.453 | 0,84 |
| La Boca | 14.765 | 13.936–15.644 | 69 | 14.602 | 0,89 |
| Vélez Sarsfield | 14.963 | 14.168–15.802 | 71 | 14.839 | 0,90 |
| Floresta | 15.002 | 14.195–15.855 | 194 | 14.879 | 0,90 |
| Parque Avellaneda | 15.006 | 14.125–15.942 | 59 | 14.855 | 0,88 |
| San Cristóbal | 15.079 | 14.428–15.760 | 243 | 15.008 | 0,94 |
| Liniers | 15.200 | 14.400–16.044 | 152 | 15.102 | 0,90 |
| Mataderos | 15.200 | 14.598–15.827 | 93 | 15.148 | 0,95 |
| Parque Patricios | 15.377 | 14.433–16.383 | 140 | 15.263 | 0,87 |
| Villa Soldati | 15.466 | 14.563–16.425 | 10 | 15.375 | 0,88 |
| Flores | 15.486 | 14.710–16.303 | 547 | 15.424 | 0,91 |
| Villa General Mitre | 15.512 | 14.762–16.300 | 72 | 15.457 | 0,92 |
| La Paternal | 15.536 | 14.745–16.369 | 110 | 15.477 | 0,91 |
| Monte Castro | 15.542 | 14.762–16.363 | 106 | 15.485 | 0,91 |
| Barracas | 15.573 | 14.710–16.486 | 220 | 15.505 | 0,89 |
| Villa Santa Rita | 15.582 | 14.677–16.544 | 110 | 15.508 | 0,88 |
| Villa Real | 15.720 | 14.733–16.773 | 7 | 15.652 | 0,86 |
| Montserrat | 15.739 | 14.800–16.737 | 274 | 15.682 | 0,88 |
| Balvanera | 15.772 | 14.970–16.618 | 533 | 15.736 | 0,91 |
| Boedo | 15.782 | 14.895–16.721 | 188 | 15.737 | 0,89 |
| San Telmo | 15.792 | 14.824–16.823 | 278 | 15.739 | 0,87 |
| Villa del Parque | 16.002 | 15.203–16.842 | 309 | 15.988 | 0,91 |
| Villa Luro | 16.031 | 15.180–16.930 | 148 | 16.019 | 0,90 |
| Almagro | 16.122 | 15.207–17.093 | 771 | 16.119 | 0,89 |
| Versalles | 16.256 | 15.195–17.391 | 29 | 16.276 | 0,85 |
| Agronomía | 16.365 | 15.349–17.449 | 27 | 16.400 | 0,86 |
| Caballito | 16.431 | 15.521–17.395 | 1089 | 16.466 | 0,89 |
| Parque Chacabuco | 16.489 | 15.667–17.354 | 175 | 16.522 | 0,91 |
| Villa Devoto | 16.541 | 15.514–17.637 | 335 | 16.605 | 0,86 |
| Villa Crespo | 16.584 | 15.703–17.514 | 581 | 16.632 | 0,90 |
| San Nicolás | 16.639 | 15.785–17.539 | 384 | 16.690 | 0,91 |
| Villa Urquiza | 16.861 | 16.012–17.754 | 847 | 16.932 | 0,91 |
| Villa Pueyrredón | 16.948 | 16.238–17.690 | 205 | 17.002 | 0,94 |
| Parque Chas | 17.002 | 16.072–17.985 | 100 | 17.105 | 0,90 |
| Villa Riachuelo | 17.004 | 15.443–18.721 | 18 | 17.398 | 0,69 |
| Chacarita | 17.118 | 16.145–18.150 | 157 | 17.247 | 0,89 |
| Villa Ortúzar | 17.318 | 16.284–18.417 | 123 | 17.493 | 0,88 |
| Saavedra | 17.403 | 16.434–18.429 | 257 | 17.563 | 0,89 |
| Colegiales | 17.684 | 16.751–18.668 | 351 | 17.858 | 0,90 |
| Recoleta | 17.703 | 16.490–19.005 | 700 | 18.032 | 0,83 |
| Coghlan | 17.901 | 17.004–18.845 | 151 | 18.079 | 0,91 |
| Belgrano | 18.145 | 16.852–19.536 | 828 | 18.618 | 0,82 |
| Retiro | 18.316 | 17.056–19.670 | 229 | 18.790 | 0,83 |
| Palermo | 18.699 | 17.438–20.051 | 759 | 19.234 | 0,84 |
| Núñez | 19.515 | 18.218–20.905 | 524 | 20.214 | 0,84 |
| Puerto Madero | 20.730 | 18.942–22.687 | 26 | 22.731 | 0,73 |
