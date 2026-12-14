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

## Alquiler · modelo `bf5b96add3a63e56`, generado el 13/12/2026

Unidad estándar: 2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados, publicada en pesos. 48 barrios. Ancho relativo mediano del IC 95 %: 11,3 %. Peso del barrio frente a la media de CABA: entre 0,37 y 0,83 (mediana 0,76).

| Barrio | Índice (ARS/m² por mes) | IC 95 % | Avisos | Sin contraer | Peso del barrio |
|---|---|---|---|---|---|
| Constitución | 14.556 | 13.799–15.356 | 127 | 14.129 | 0,78 |
| Nueva Pompeya | 14.990 | 14.025–16.023 | 28 | 14.408 | 0,66 |
| Floresta | 15.013 | 14.249–15.817 | 194 | 14.716 | 0,79 |
| Villa Lugano | 15.074 | 14.150–16.058 | 110 | 14.606 | 0,69 |
| La Boca | 15.271 | 14.406–16.189 | 69 | 14.959 | 0,74 |
| San Cristóbal | 15.329 | 14.599–16.095 | 243 | 15.143 | 0,82 |
| Vélez Sarsfield | 15.490 | 14.787–16.227 | 71 | 15.355 | 0,83 |
| La Paternal | 15.578 | 14.767–16.435 | 110 | 15.410 | 0,78 |
| Parque Avellaneda | 15.606 | 14.726–16.538 | 59 | 15.407 | 0,74 |
| Monte Castro | 15.683 | 14.822–16.593 | 106 | 15.522 | 0,76 |
| Balvanera | 15.688 | 14.863–16.559 | 533 | 15.545 | 0,78 |
| Parque Patricios | 15.690 | 14.744–16.696 | 140 | 15.483 | 0,70 |
| Barracas | 15.852 | 14.906–16.859 | 220 | 15.714 | 0,71 |
| Mataderos | 15.865 | 15.113–16.656 | 93 | 15.794 | 0,82 |
| Boedo | 15.871 | 15.038–16.750 | 188 | 15.780 | 0,78 |
| Montserrat | 15.877 | 15.056–16.743 | 274 | 15.791 | 0,79 |
| Villa Santa Rita | 15.880 | 15.083–16.719 | 110 | 15.801 | 0,80 |
| Liniers | 15.905 | 15.043–16.816 | 152 | 15.816 | 0,76 |
| Villa General Mitre | 15.916 | 15.112–16.762 | 72 | 15.844 | 0,80 |
| San Nicolás | 15.923 | 15.070–16.825 | 384 | 15.842 | 0,77 |
| Villa Soldati | 15.929 | 14.822–17.120 | 10 | 15.757 | 0,60 |
| Villa Real | 16.125 | 15.172–17.138 | 7 | 16.097 | 0,72 |
| Villa Crespo | 16.216 | 15.143–17.364 | 581 | 16.227 | 0,64 |
| Flores | 16.279 | 15.392–17.218 | 547 | 16.306 | 0,76 |
| San Telmo | 16.301 | 15.387–17.268 | 278 | 16.337 | 0,75 |
| Agronomía | 16.319 | 15.440–17.248 | 27 | 16.357 | 0,77 |
| Recoleta | 16.341 | 15.330–17.419 | 700 | 16.407 | 0,69 |
| Villa del Parque | 16.377 | 15.555–17.243 | 309 | 16.424 | 0,80 |
| Versalles | 16.394 | 15.475–17.367 | 29 | 16.462 | 0,75 |
| Almagro | 16.399 | 15.479–17.373 | 771 | 16.468 | 0,75 |
| Parque Chacabuco | 16.457 | 15.628–17.330 | 175 | 16.524 | 0,80 |
| Villa Devoto | 16.525 | 15.462–17.660 | 335 | 16.695 | 0,66 |
| Caballito | 16.547 | 15.619–17.530 | 1089 | 16.668 | 0,75 |
| Villa Luro | 16.585 | 15.732–17.485 | 148 | 16.693 | 0,79 |
| Villa Riachuelo | 16.680 | 15.233–18.264 | 18 | 17.532 | 0,37 |
| Retiro | 16.735 | 15.609–17.944 | 229 | 17.063 | 0,63 |
| Parque Chas | 16.742 | 15.870–17.662 | 100 | 16.898 | 0,78 |
| Belgrano | 16.755 | 15.555–18.049 | 828 | 17.177 | 0,58 |
| Villa Pueyrredón | 16.940 | 16.165–17.751 | 205 | 17.093 | 0,83 |
| Palermo | 16.972 | 15.807–18.222 | 759 | 17.479 | 0,61 |
| Villa Ortúzar | 17.043 | 15.988–18.168 | 123 | 17.442 | 0,69 |
| Chacarita | 17.089 | 16.170–18.061 | 157 | 17.371 | 0,77 |
| Saavedra | 17.326 | 16.399–18.305 | 257 | 17.680 | 0,77 |
| Villa Urquiza | 17.328 | 16.376–18.336 | 847 | 17.710 | 0,76 |
| Puerto Madero | 17.399 | 15.942–18.989 | 26 | 19.244 | 0,42 |
| Colegiales | 17.469 | 16.409–18.598 | 351 | 18.044 | 0,70 |
| Coghlan | 17.556 | 16.649–18.513 | 151 | 17.948 | 0,79 |
| Núñez | 18.715 | 17.608–19.892 | 524 | 19.820 | 0,72 |
