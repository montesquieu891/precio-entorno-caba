"""Remedios para la deriva del mercado, evaluados en la prueba hacia adelante.

El modelo subestima los avisos que recién salen al mercado: se publican más caros que el stock con el que se
entrenó. Se prueban dos remedios, y cada uno entra al procedimiento solo si baja el MAE hacia adelante con un
IC del 95 % que excluye el 0:

1. **Pesos por recencia.** Cada aviso de entrenamiento pesa 0,5^(antigüedad / vida media), con la antigüedad
   medida desde la fecha de corte. La vida media se elige **antes del corte**, con una validación temporal
   interna (entrena con lo anterior a un corte interno y valida con los avisos nuevos posteriores).
2. **Corrección del sesgo reciente.** Con la misma validación interna se mide la mediana del residuo log en los
   avisos nuevos; la estimación final se multiplica por exp(mediana). Es un ajuste de nivel, no de forma.

La validación interna nunca mira la prueba: usa solo avisos vistos antes del corte.
"""

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import TransformedTargetRegressor

from actores.analytics.src.entrada import inputs
from precio_entorno.validacion_temporal import exclude_seen

HALF_LIVES = (7, 14, 30)  # días
INNER_SHARE = 0.3          # último 30 % de los avisos nuevos anteriores al corte
MIN_INNER = 30


def weight_key(estimator):
    """Nombre del parámetro de ajuste que lleva los pesos hasta el último paso del pipeline."""
    inner = estimator.regressor if isinstance(estimator, TransformedTargetRegressor) else estimator
    return f'{inner.steps[-1][0]}__sample_weight'


def recency_weights(captured, cut, half_life):
    """0,5^(días antes del corte / vida media); 1 para todo si la vida media es None."""
    if half_life is None:
        return np.ones(len(captured))
    age = (pd.Timestamp(cut) - pd.to_datetime(captured)).dt.total_seconds().to_numpy() / 86_400
    return np.power(0.5, np.clip(age, 0, None) / half_life)


def fit(estimator, train, numeric, categorical, cut, half_life=None):
    """Ajusta una copia del estimador con los avisos aptos y, si hay vida media, con pesos por recencia."""
    rows = train[train['entrena']] if 'entrena' in train else train
    params = {weight_key(estimator): recency_weights(rows['captured_at'], cut, half_life)} if half_life else {}
    return clone(estimator).fit(inputs(rows, numeric, categorical), rows['precio_m2'], **params)


def inner_split(train, split_neighbors):
    """Validación temporal interna: (corte interno, entrenamiento anterior, avisos nuevos posteriores)."""
    new = train.loc[train['origen_captura'] == 'incremental', 'captured_at'].sort_values()
    if len(new) < MIN_INNER / INNER_SHARE:
        return None
    cut = new.iloc[int(len(new) * (1 - INNER_SHARE))].normalize()
    before = train[train['captured_at'] < cut]
    after, _ = exclude_seen(train[(train['captured_at'] >= cut) & (train['origen_captura'] == 'incremental')], before)
    # El corte cae en el primer día si casi todo lo `incremental` es de ese día: sin pasado, no hay validación.
    if len(after) < MIN_INNER or len(before) < MIN_INNER:
        return None
    before, after = split_neighbors(before, after)
    return cut, before, after


def inner_errors(estimator, split, numeric, categorical, half_life):
    cut, before, after = split
    model = fit(estimator, before, numeric, categorical, cut, half_life)
    pred = model.predict(inputs(after, numeric, categorical))
    return pred, after['precio_m2'].to_numpy()


def choose_half_life(estimator, split, numeric, categorical):
    """Vida media con menor MAE en la validación interna (None = sin pesos), y el MAE de cada opción."""
    maes = {}
    for half_life in (None, *HALF_LIVES):
        pred, y = inner_errors(estimator, split, numeric, categorical, half_life)
        maes[half_life] = float(np.mean(np.abs(pred - y)))
    best = min(maes, key=maes.get)
    return best, {str(k): round(v, 1) for k, v in maes.items()}


def recent_bias(estimator, split, numeric, categorical, half_life=None):
    """Mediana del residuo log (observado / estimado) en los avisos nuevos de la validación interna."""
    pred, y = inner_errors(estimator, split, numeric, categorical, half_life)
    return float(np.median(np.log(y / pred)))


def remedies(estimator, train, test, cut, numeric, categorical, split_neighbors):
    """Estimaciones de la prueba con cada remedio y lo que se eligió adentro. None si no hay validación interna."""
    split = inner_split(train, split_neighbors)
    if split is None:
        return None
    half_life, inner = choose_half_life(estimator, split, numeric, categorical)
    bias = recent_bias(estimator, split, numeric, categorical)
    x_test = inputs(test, numeric, categorical)
    base = fit(estimator, train, numeric, categorical, cut).predict(x_test)
    weighted = fit(estimator, train, numeric, categorical, cut, half_life).predict(x_test) if half_life else base
    return {
        'corte_interno': str(split[0])[:10], 'avisos_validacion_interna': int(len(split[2])),
        'vida_media_dias': half_life, 'mae_interno_por_vida_media': inner, 'sesgo_log_reciente': round(bias, 4),
        'estimaciones': {'Sin remedio': base, 'Pesos por recencia': weighted,
                         'Corrección de sesgo reciente': base * np.exp(bias)},
    }
