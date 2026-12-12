"""Rangos de precio de publicación con regresión cuantílica conformalizada (CQR), con cobertura por cola.

Para cada aviso se estima un rango P10–P90 de USD/m²: dos HGB con pérdida cuantílica sobre log(USD/m²) dan
los bordes, y la conformalización los corrige con los errores observados en avisos que el modelo no vio. Cada
cola se calibra por separado (CQR asimétrico): por la deriva, el modelo se queda corto sobre todo por arriba,
y un ajuste simétrico escondería que una cola falla. La calibración es por tipo de unidad (Mondrian): un
emprendimiento con muchas unidades a la venta se publica más caro y más disperso que una unidad suelta, y es
la causa principal del error en avisos nuevos. Un tipo con menos de `MIN_BY_SEGMENT` errores usa el global.

Se comparan dos calibraciones en la prueba hacia adelante:
- **cv**: errores fuera de pliegue de todo el entrenamiento (muchos, pero del mercado de antes);
- **reciente**: errores en los avisos nuevos de la validación temporal interna (pocos, pero del mercado actual).
Se elige la que deja las dos colas a menos de `TOLERANCE` de lo nominal; si las dos cumplen, `cv`.
"""

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import TransformedTargetRegressor
from sklearn.model_selection import GroupKFold

from actores.analytics.src.entorno import building_segment
from actores.analytics.src.entrada import inputs
from entrenamiento.deriva import inner_split

ALPHA_TAIL = 0.10      # cada cola: rango del 80 %
TOLERANCE = 0.05
MIN_BY_SEGMENT = 200
FOLDS = 5


def quantile_models(numeric, categorical, params):
    """Par de estimadores (P10, P90) con la misma estructura que el HGB (log) elegido."""
    from entrenamiento.evaluar import hgb_pipeline  # import diferido: evaluar importa este módulo
    log = dict(func=np.log, inverse_func=np.exp, check_inverse=False)
    base = TransformedTargetRegressor(regressor=hgb_pipeline(numeric, categorical, 'quantile'), **log)
    base.set_params(**{k: v for k, v in params.items() if k.startswith('regressor__modelo__')})
    return tuple(clone(base).set_params(regressor__modelo__quantile=q) for q in (ALPHA_TAIL, 1 - ALPHA_TAIL))


def fit_quantiles(train, numeric, categorical, params):
    rows = train[train['entrena']] if 'entrena' in train else train
    x, y = inputs(rows, numeric, categorical), rows['precio_m2']
    return tuple(model.fit(x, y) for model in quantile_models(numeric, categorical, params))


def predict_quantiles(models, frame, numeric, categorical):
    x = inputs(frame, numeric, categorical)
    return models[0].predict(x), models[1].predict(x)


def conformity(low, high, y):
    """Errores de cada cola en log: positivo si el precio quedó afuera del borde."""
    y = np.asarray(y, dtype=float)
    return np.log(low) - np.log(y), np.log(y) - np.log(high)


def conformal_quantile(scores, alpha=ALPHA_TAIL):
    """Cuantil conformal (n + 1)(1 − α) / n de los errores de una cola."""
    scores = np.sort(np.asarray(scores, dtype=float))
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    return float(np.quantile(scores, level, method='higher'))


def segments(frame):
    units = frame['unidades_mismo_edificio'] if 'unidades_mismo_edificio' in frame else np.full(len(frame), np.nan)
    return building_segment(np.asarray(units, dtype=float))


def offsets(score_low, score_high, groups, min_n=MIN_BY_SEGMENT):
    """Ajuste de cada cola, global y por tipo de unidad con suficientes errores."""
    frame = pd.DataFrame({'low': score_low, 'high': score_high, 'segment': np.asarray(groups)})
    by_segment = {str(s): (conformal_quantile(g['low']), conformal_quantile(g['high']))
                  for s, g in frame.groupby('segment') if len(g) >= min_n}
    return {'global': (conformal_quantile(frame['low']), conformal_quantile(frame['high'])),
            'por_tipo': by_segment, 'n': int(len(frame))}


def adjust(low, high, groups, adj):
    """Bordes corregidos: cada aviso usa el ajuste de su tipo de unidad si existe, si no el global."""
    pairs = [adj['por_tipo'].get(str(s), adj['global']) for s in np.asarray(groups)]
    c = np.array(pairs, dtype=float).reshape(-1, 2)
    return np.asarray(low) * np.exp(-c[:, 0]), np.asarray(high) * np.exp(c[:, 1])


def oof_offsets(train, numeric, categorical, params, split_neighbors):
    """Calibración `cv`: errores fuera de pliegue (por inmueble) de los modelos cuantílicos."""
    rows = train[train['entrena']] if 'entrena' in train else train
    low, high = np.empty(len(rows)), np.empty(len(rows))
    for a, b in GroupKFold(min(FOLDS, rows['grupo'].nunique())).split(rows, groups=rows['grupo']):
        fold_train, fold_test = split_neighbors(rows.iloc[a], rows.iloc[b])
        low[b], high[b] = predict_quantiles(fit_quantiles(fold_train, numeric, categorical, params),
                                            fold_test, numeric, categorical)
    return offsets(*conformity(low, high, rows['precio_m2']), segments(rows))


def recent_offsets(train, numeric, categorical, params, split_neighbors):
    """Calibración `reciente`: errores en los avisos nuevos de la validación interna (solo global)."""
    split = inner_split(train, split_neighbors)
    if split is None:
        return None
    _, before, after = split
    low, high = predict_quantiles(fit_quantiles(before, numeric, categorical, params), after, numeric, categorical)
    return offsets(*conformity(low, high, after['precio_m2']), segments(after), min_n=np.inf)


def coverage(low, high, y):
    """Proporción por debajo y por encima del rango (cada una debería rondar α) y ancho relativo mediano."""
    from entrenamiento.evaluar import wilson  # import diferido: evaluar importa este módulo
    y = np.asarray(y, dtype=float)
    below, above = int((y < low).sum()), int((y > high).sum())
    width = (np.asarray(high) - np.asarray(low)) / ((np.asarray(high) + np.asarray(low)) / 2)
    return {'n': int(len(y)), 'debajo': round(below / len(y), 3), 'debajo_ic95': wilson(below, len(y)),
            'encima': round(above / len(y), 3), 'encima_ic95': wilson(above, len(y)),
            'ancho_relativo_mediano': round(float(np.median(width)), 3), 'esperado_por_cola': ALPHA_TAIL}


def coverage_by_segment(low, high, test, calibrations):
    """Cobertura con la calibración `cv` dentro de cada tipo de unidad de la prueba."""
    if calibrations.get('cv') is None:
        return {}
    adj_low, adj_high = adjust(low, high, segments(test), calibrations['cv'])
    kinds = pd.Series(segments(test), index=test.index)
    y = test['precio_m2'].to_numpy()
    return {kind: coverage(adj_low[rows], adj_high[rows], y[rows])
            for kind, rows in kinds.groupby(kinds).indices.items() if len(rows) >= 15}


def within_tolerance(result):
    return (abs(result['debajo'] - ALPHA_TAIL) <= TOLERANCE) and (abs(result['encima'] - ALPHA_TAIL) <= TOLERANCE)


def choose(results):
    """`cv` si sus dos colas están dentro de la tolerancia; si no, la de menor desvío máximo."""
    ok = [m for m in ('cv', 'reciente') if m in results and within_tolerance(results[m])]
    if ok:
        return ok[0]
    deviation = {m: max(abs(r['debajo'] - ALPHA_TAIL), abs(r['encima'] - ALPHA_TAIL)) for m, r in results.items()}
    return min(deviation, key=deviation.get)


def forward_intervals(train, test, numeric, categorical, params, split_neighbors):
    """Cobertura por cola en la prueba hacia adelante con cada calibración, y la elegida."""
    low, high = predict_quantiles(fit_quantiles(train, numeric, categorical, params), test, numeric, categorical)
    y = test['precio_m2'].to_numpy()
    calibrations = {'cv': oof_offsets(train, numeric, categorical, params, split_neighbors),
                    'reciente': recent_offsets(train, numeric, categorical, params, split_neighbors)}
    results = {'sin_conformalizar': coverage(low, high, y)}
    for name, adj in calibrations.items():
        if adj is not None:
            results[name] = coverage(*adjust(low, high, segments(test), adj), y)
    results['por_tipo'] = coverage_by_segment(low, high, test, calibrations)
    chosen = choose({k: v for k, v in results.items() if k in calibrations and v is not None})
    return {'metodo_elegido': chosen, 'cobertura': results,
            'dentro_de_tolerancia': within_tolerance(results[chosen]), 'tolerancia': TOLERANCE}


def train_intervals(df, numeric, categorical, params, method, split_neighbors):
    """Modelos cuantílicos con todos los avisos y el ajuste del método elegido en la evaluación."""
    full = split_neighbors(df)
    models = fit_quantiles(full, numeric, categorical, params)
    adj = recent_offsets(df, numeric, categorical, params, split_neighbors) if method == 'reciente' else None
    used = 'reciente' if adj else 'cv'
    adj = adj or oof_offsets(df, numeric, categorical, params, split_neighbors)
    return {'bajo': models[0], 'alto': models[1], 'ajuste': adj, 'alfa_por_cola': ALPHA_TAIL, 'metodo': used}
