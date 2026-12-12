"""Incertidumbre del modelo en el índice por barrio (`precio_entorno.valuaciones`).

El índice de un barrio es el USD/m² que el modelo espera por una unidad estándar en las ubicaciones de sus avisos.
Tiene dos fuentes de incertidumbre:
1. **qué ubicaciones tiene el barrio**: la mide el servicio con un bootstrap por edificio sobre los avisos vigentes;
2. **el modelo mismo**: otro conjunto de avisos de entrenamiento daría otro modelo. Se mide acá, porque hace falta
   reajustar: se remuestrean bloques (inmueble y edificio) con reposición, se reajusta la configuración elegida,
   se predice la unidad estándar en los avisos del entrenamiento y se calcula el promedio log de cada barrio. El
   desvío entre reajustes viaja en el artefacto (`indice_incertidumbre`) y el servicio lo suma a la varianza (1).

Las dos varianzas se suman como si fueran independientes. Es una aproximación: el desvío del modelo se mide sobre
los avisos del entrenamiento y se aplica a los vigentes, que en su mayoría son los mismos.
"""

import numpy as np
import pandas as pd
from sklearn.base import clone

from actores.analytics.src.entrada import DERIVED, inputs

DRAWS = 50


def standard_matrix(df, numeric, categorical, unit):
    """Matriz del modelo con la estructura de `unit` y la ubicación de cada aviso."""
    located = df.drop(columns=[c for c in DERIVED if c in df]).assign(**unit)
    return inputs(located, numeric, categorical)


def refit_means(estimator, train, x_std, barrios, numeric, categorical, rng):
    """Promedio log por barrio de la unidad estándar con un modelo reajustado sobre un remuestreo por bloques."""
    blocks = train['grupo'].unique()
    chosen = pd.Series(rng.choice(blocks, size=len(blocks), replace=True)).value_counts()
    sample = train.loc[train.index.repeat(train['grupo'].map(chosen).fillna(0).astype(int))]
    model = clone(estimator).fit(inputs(sample, numeric, categorical), sample['precio_m2'])
    return pd.Series(np.log(model.predict(x_std))).groupby(barrios.to_numpy()).mean()


def model_uncertainty(estimator, df, numeric, categorical, unit, draws=DRAWS, seed=0):
    """{barrio: desvío log del índice entre reajustes} y la cantidad de reajustes."""
    from precio_entorno.valuaciones import index_locations

    train = df[df['entrena']] if 'entrena' in df else df
    located = index_locations(df, unit)  # las mismas ubicaciones que usa el índice publicado
    x_std = standard_matrix(located, numeric, categorical, unit)
    rng = np.random.default_rng(seed)
    means = pd.DataFrame([refit_means(estimator, train, x_std, located['neighborhood'], numeric, categorical, rng)
                          for _ in range(draws)])
    return {'desvio_log': {str(k): round(float(v), 5) for k, v in means.std(ddof=1).items()}, 'reajustes': draws}
