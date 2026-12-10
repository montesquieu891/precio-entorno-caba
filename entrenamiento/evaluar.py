"""Protocolo único de evaluación del modelo de precios publicados de venta (USD/m²).

    python -m entrenamiento.evaluar                     # usa data/processed/dataset-base
    python -m entrenamiento.evaluar --corte 2026-11-29 --remuestreos 1000

Un solo número por modelo, todos con el mismo protocolo:

1. **CV anidada agrupada.** Afuera, `GroupKFold(5)` por `grupo`: un aviso y sus copias en otras fuentes
   quedan siempre del mismo lado. Adentro, `GroupKFold(3)` elige los hiperparámetros de cada familia
   y **también la familia**. Así el MAE externo mide el *procedimiento* completo, que es lo que se
   publica después de reajustar con todos los datos. Elegir la familia mirando las mismas predicciones
   fuera de pliegue daría un número optimista (la «maldición del ganador»).
2. **Prueba hacia adelante**, solo confirmatoria y nunca usada para elegir. Entrena con avisos vistos
   antes del corte y prueba con los avisos *nuevos en el mercado* (`origen_captura = incremental`)
   publicados desde el corte, sin ids ni copias probables vistas en el entrenamiento.
3. **Sensibilidad espacial.** La misma configuración con grupos de celdas de ~1 km mide cuánto del
   acierto viene de tener vecinos casi idénticos en el entrenamiento.

Los errores de carga (`entrena = False`) no entran al ajuste pero sí a la medición, informada con y
sin ellos. Cortes: por fuente, barrio, tercil de precio, origen y campos completos contra básicos.
Los intervalos son del 95 % por bootstrap de grupos. Son precios de publicación, no tasaciones.
"""

import argparse
import json
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from actores.analytics.src.entrada import inputs
from actores.analytics.src.negocio import conformal_p
from entrenamiento.comparar_modelos import feature_sets, load_dataset
from entrenamiento.modelo import comparables, OSM_GROUPS
from precio_entorno.descripcion import PRICE_FIELDS
from precio_entorno.validacion_temporal import exclude_seen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / 'data/processed/dataset-base/dataset_modelo.csv'
DEFAULT_REPORT = ROOT / 'reports/modelo'
DEFAULT_OUT = ROOT / 'data/processed/evaluacion'
SEED = 42
OUTER, INNER = 5, 3
REFERENCE = 'Mediana de comparables'
BASIC_FIELDS = ['covered_area', 'total_area_m2', 'rooms', 'latitude', 'longitude']
POI_FIELDS = list(OSM_GROUPS)
CELL_DEG = (0.009, 0.011)  # ~1 km en latitud y longitud en CABA


def model_features(df):
    """Variables del procedimiento, decididas por la ablación (`reports/modelo/ablacion.json`):
    las de `comparar_modelos.feature_sets` más `ratio_cubierta`, que baja el MAE con un IC que excluye
    el 0, y sin la fuente (`agency`), cuyo ΔMAE al quitarla fue −0,2 con IC [−2,3; 2,0]."""
    numeric, _ = feature_sets(df, control_agency=False)
    return numeric + ['ratio_cubierta'], ['neighborhood']


def hgb_pipeline(numeric, categorical, loss):
    prep = ColumnTransformer([
        ('num', 'passthrough', numeric),
        ('cat', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=np.nan), categorical),
    ])
    return Pipeline([('prep', prep), ('modelo', HistGradientBoostingRegressor(
        loss=loss, learning_rate=0.05, max_iter=300, early_stopping=False, random_state=SEED,
        categorical_features=[False] * len(numeric) + [True] * len(categorical)))])


def candidates(numeric, categorical):
    """Familias fijadas antes de mirar resultados: {nombre: (estimador en USD/m², grilla)}.

    Todas predicen USD/m²; las de objetivo logarítmico lo transforman adentro, así el puntaje
    de la búsqueda interna es siempre el MAE en USD/m².
    """
    ridge = make_pipeline(ColumnTransformer([
        ('num', make_pipeline(SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True),
                              StandardScaler()), numeric),
        ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), categorical),
    ]), Ridge())
    configs = [dict(modelo__max_leaf_nodes=[leaves], modelo__min_samples_leaf=[leaf],
                    modelo__l2_regularization=[l2]) for leaves, leaf, l2 in
               [(31, 10, 0.0), (15, 20, 1.0), (31, 30, 5.0)]]
    log = dict(func=np.log, inverse_func=np.exp, check_inverse=False)
    return {
        'Ridge (log)': (TransformedTargetRegressor(regressor=ridge, **log),
                        {'regressor__ridge__alpha': [1, 10, 100]}),
        'HGB (USD/m², pérdida absoluta)': (hgb_pipeline(numeric, categorical, 'absolute_error'), configs),
        'HGB (log)': (TransformedTargetRegressor(regressor=hgb_pipeline(numeric, categorical, 'squared_error'), **log),
                      [prefixed(c, 'regressor__') for c in configs]),
    }


def prefixed(config, prefix):
    return {prefix + k: v for k, v in config.items()}


def tune(name, estimator, grid, x, y, groups):
    """Búsqueda interna agrupada de una familia; devuelve la búsqueda ajustada."""
    splits = list(GroupKFold(min(INNER, groups.nunique())).split(x, groups=groups))
    search = GridSearchCV(estimator, grid, cv=splits, scoring='neg_mean_absolute_error', n_jobs=1,
                          error_score='raise')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', ConvergenceWarning)
        return search.fit(x, y)


def select(train, numeric, categorical, families=None):
    """El procedimiento que se publica: ajusta cada familia y elige la de menor MAE interno.

    Devuelve (nombre elegido, estimador elegido, {familia: búsqueda}). Solo usa `train`.
    """
    fit_rows = train[train['entrena']] if 'entrena' in train else train
    x = inputs(fit_rows, numeric, categorical)
    searches = {name: tune(name, est, grid, x, fit_rows['precio_m2'], fit_rows['grupo'])
                for name, (est, grid) in candidates(numeric, categorical).items()
                if families is None or name in families}
    best = min(searches, key=lambda n: -searches[n].best_score_)
    return best, searches[best].best_estimator_, searches


def masked(df, keep):
    """Copia con las variables numéricas fuera de `keep` vacías: simula un aviso con menos campos."""
    out = df.copy()
    optional = POI_FIELDS + ['age_years', 'garages'] + list(PRICE_FIELDS)
    drop = [c for c in optional if c in out and c not in keep]
    out[drop] = np.nan
    return out


def fold_rows(train, test, fold, numeric, categorical):
    """Predicciones de un pliegue externo: referencia, cada familia y el procedimiento (con y sin campos)."""
    chosen, _, searches = select(train, numeric, categorical)
    x_test = inputs(test, numeric, categorical)
    base = test[['id', 'grupo', 'agency', 'neighborhood', 'origen_captura', 'entrena', 'precio_m2',
                 'age_years', 'captured_at']].copy()
    base['fold'] = fold
    ref, _ = comparables(train[train['entrena']], test)
    rows = [base.assign(modelo=REFERENCE, estimacion=ref)]
    rows += [base.assign(modelo=name, estimacion=search.predict(x_test), parametros=json.dumps(search.best_params_))
             for name, search in searches.items()]
    best = searches[chosen]
    rows.append(base.assign(modelo='Procedimiento publicado', estimacion=best.predict(x_test),
                            familia_elegida=chosen))
    rows.append(base.assign(modelo='Procedimiento · solo campos básicos', familia_elegida=chosen,
                            estimacion=best.predict(inputs(masked(test, BASIC_FIELDS), numeric, categorical))))
    rows.append(base.assign(modelo='Procedimiento · básicos + entorno', familia_elegida=chosen,
                            estimacion=best.predict(inputs(masked(test, BASIC_FIELDS + POI_FIELDS),
                                                           numeric, categorical))))
    summary = ' · '.join(f'{n} {-s.best_score_:.0f}' for n, s in searches.items())
    return rows, f'elegido {chosen} · {summary}'


def nested_cv(df, numeric, categorical, progress=print):
    """Predicciones fuera de pliegue de cada familia, del procedimiento y de la referencia."""
    rows = []
    folds = list(GroupKFold(OUTER).split(df, groups=df['grupo']))
    for fold, (a, b) in enumerate(folds, 1):
        start = time.perf_counter()
        fold_predictions, summary = fold_rows(df.iloc[a], df.iloc[b], fold, numeric, categorical)
        rows += fold_predictions
        progress(f'Pliegue {fold}/{OUTER}: {summary} · {time.perf_counter() - start:.0f} s')
    oof = pd.concat(rows, ignore_index=True)
    oof['error'] = oof['estimacion'] - oof['precio_m2']
    return oof


def cluster_bootstrap(frame, value, draws, seed=SEED):
    """IC 95 % de la media de `value` remuestreando grupos enteros (copias de una propiedad juntas)."""
    by_group = frame.groupby('grupo')[value].agg(['sum', 'size'])
    if len(by_group) < 2:
        return [None, None]
    sums, sizes = by_group['sum'].to_numpy(), by_group['size'].to_numpy()
    idx = np.random.default_rng(seed).integers(len(by_group), size=(draws, len(by_group)))
    return [round(float(q), 1) for q in np.quantile(sums[idx].sum(axis=1) / sizes[idx].sum(axis=1), [0.025, 0.975])]


def scores(frame, draws):
    err = frame['error']
    rel = err.abs() / frame['precio_m2']
    return {'n': int(len(frame)), 'grupos': int(frame['grupo'].nunique()),
            'mae': round(float(err.abs().mean()), 1),
            'mae_ic95': cluster_bootstrap(frame.assign(_abs=err.abs()), '_abs', draws),
            'mdape_pct': round(100 * float(rel.median()), 1),
            'sesgo_mediano': round(float(err.median()), 1),
            'dentro_20_pct': round(float((rel <= 0.20).mean()), 3)}


def paired_delta(oof, model, baseline, draws):
    """ΔMAE (modelo − referencia) sobre las mismas filas, con IC por bootstrap de grupos."""
    left = oof[oof['modelo'] == model].set_index('id')
    right = oof[oof['modelo'] == baseline].set_index('id').reindex(left.index)
    frame = pd.DataFrame({'grupo': left['grupo'], 'd': left['error'].abs() - right['error'].abs()})
    return {'delta_mae': round(float(frame['d'].mean()), 1), 'ic95': cluster_bootstrap(frame, 'd', draws)}


def breakdowns(part, draws, min_n=30):
    """MAE, MdAPE y sesgo por fuente, barrio, tercil de precio, origen y completitud."""
    # Tercil de la estimación, no del precio observado: cortar por el objetivo fabrica regresión a la media.
    part = part.assign(tercil=pd.qcut(part['estimacion'], 3, labels=['bajo', 'medio', 'alto']).astype(str),
                       campos=np.where(part['age_years'].notna(), 'con antigüedad', 'sin antigüedad'))
    cuts = [('agency', 'fuente'), ('neighborhood', 'barrio'), ('tercil', 'tercil_estimacion'),
            ('origen_captura', 'origen'), ('campos', 'campos')]
    return {label: by_group(part, column, draws, min_n) for column, label in cuts}


def by_group(part, column, draws, min_n):
    return {str(k): scores(g, draws) for k, g in part.groupby(column) if len(g) >= min_n}


def summarize_cv(oof, draws):
    models = list(dict.fromkeys(oof['modelo']))
    clean = oof[oof['entrena']]
    report = {'modelos': {m: {'todos': scores(oof[oof['modelo'] == m], draws),
                              'sin_errores_de_carga': scores(clean[clean['modelo'] == m], draws)}
                          for m in models}}
    for m in models:
        if m != REFERENCE:
            report['modelos'][m]['vs_referencia'] = paired_delta(oof, m, REFERENCE, draws)
    chosen = oof.loc[oof['modelo'] == 'Procedimiento publicado', ['fold', 'familia_elegida']].drop_duplicates()
    report['familia_elegida_por_pliegue'] = dict(zip(chosen['fold'].astype(str), chosen['familia_elegida']))
    report['cortes_procedimiento'] = breakdowns(oof[oof['modelo'] == 'Procedimiento publicado'], draws)
    return report


def default_cut(df, share=0.3):
    """Fecha que deja el último `share` de los avisos nuevos en el mercado para la prueba hacia adelante."""
    dates = df.loc[df['origen_captura'] == 'incremental', 'captured_at'].sort_values()
    if dates.empty:
        raise ValueError('No hay avisos incrementales para la prueba hacia adelante.')
    return dates.iloc[int(len(dates) * (1 - share))].normalize()


def wilson(k, n, z=1.96):
    """Intervalo de Wilson del 95 % para una proporción k/n."""
    if n == 0:
        return [None, None]
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(float(c - h), 3), round(float(c + h), 3)]


def alert_calibration(residual, sources, calibration):
    """Proporción de avisos nuevos con p conformal ≤ α. Si supera α por más que su intervalo, la alerta
    daría más falsas gangas que las prometidas (deriva); por debajo, es conservadora."""
    p = conformal_p(residual, sources, calibration)
    out = {}
    for alpha in (0.05, 0.10):
        k = int((p <= alpha).sum())
        out[f'p_menor_{alpha:.2f}'] = {'proporcion': round(k / len(p), 3), 'ic95': wilson(k, len(p)),
                                       'esperado': alpha, 'anticonservadora': bool(wilson(k, len(p))[0] > alpha)}
    return out


def oof_calibration(oof, before=None):
    """Residuos log fuera de pliegue del procedimiento (avisos sin errores de carga), opcionalmente antes de una fecha."""
    rows = oof[(oof['modelo'] == 'Procedimiento publicado') & oof['entrena'].astype(bool)]
    if before is not None:
        rows = rows[pd.to_datetime(rows['captured_at']) < before]
    return {'global': np.sort(np.log(rows['precio_m2'] / rows['estimacion']).to_numpy()), 'por_fuente': {}}


def forward_test(df, numeric, categorical, cut, draws, calibration=None):
    """Entrena antes del corte y prueba con avisos nuevos en el mercado desde el corte."""
    train = df[df['captured_at'] < cut]
    new = df[(df['captured_at'] >= cut) & (df['origen_captura'] == 'incremental')]
    test, exclusions = exclude_seen(new, train)
    if test.empty:
        return {'corte': str(cut)[:10], 'exclusiones': exclusions, 'nota': 'Sin avisos para evaluar.'}
    chosen, best, _ = select(train, numeric, categorical)
    ref, _ = comparables(train[train['entrena']], test)
    frame = test[['id', 'grupo', 'agency', 'precio_m2', 'entrena']].copy()
    pred = best.predict(inputs(test, numeric, categorical))
    model_rows = frame.assign(modelo='Procedimiento publicado', error=pred - frame['precio_m2'])
    ref_rows = frame.assign(modelo=REFERENCE, error=ref - frame['precio_m2'])
    both = pd.concat([model_rows, ref_rows], ignore_index=True)
    return {'corte': str(cut)[:10], 'entrenamiento': int(len(train)), 'familia_elegida': chosen,
            'exclusiones': exclusions,
            'procedimiento': scores(model_rows, draws), 'referencia': scores(ref_rows, draws),
            'vs_referencia': paired_delta(both, 'Procedimiento publicado', REFERENCE, draws),
            'por_fuente': {k: scores(g, draws) for k, g in model_rows.groupby('agency') if len(g) >= 15},
            'calibracion_alerta': (alert_calibration(np.log(frame['precio_m2'] / pred), frame['agency'], calibration)
                                   if calibration else None)}


def spatial_cells(df):
    """Celda de ~1 km; los avisos sin pin quedan agrupados por barrio."""
    cell = ((df['latitude'] // CELL_DEG[0]).astype('Int64').astype(str) + '_'
            + (df['longitude'] // CELL_DEG[1]).astype('Int64').astype(str))
    return np.where(df['latitude'].notna() & df['longitude'].notna(), 'c' + cell, 'b' + df['neighborhood'])


def fixed_oof_errors(df, groups, estimator, numeric, categorical):
    """Errores fuera de pliegue de una configuración fija con los grupos de partición dados."""
    errors = np.empty(len(df))
    for a, b in GroupKFold(OUTER).split(df, groups=groups):
        train = df.iloc[a]
        train = train[train['entrena']]
        model = clone(estimator).fit(inputs(train, numeric, categorical), train['precio_m2'])
        errors[b] = model.predict(inputs(df.iloc[b], numeric, categorical)) - df['precio_m2'].iloc[b]
    return errors


def spatial_sensitivity(df, numeric, categorical, family, params, draws):
    """Misma familia y parámetros, con pliegues por celda espacial contra pliegues por grupo."""
    estimator = clone(candidates(numeric, categorical)[family][0]).set_params(**params)
    out = {}
    for label, groups in [('grupo', df['grupo']), ('celda_1km', pd.Series(spatial_cells(df), index=df.index))]:
        errors = fixed_oof_errors(df, groups, estimator, numeric, categorical)
        out[label] = scores(df[['grupo', 'precio_m2']].assign(error=errors), draws)
    out['optimismo_mae'] = round(out['celda_1km']['mae'] - out['grupo']['mae'], 1)
    return out


def most_chosen_params(oof):
    rows = oof[oof['modelo'] == 'Procedimiento publicado'][['fold', 'familia_elegida']].drop_duplicates()
    family = rows['familia_elegida'].mode().iloc[0]
    params = oof.loc[oof['modelo'] == family, 'parametros'].mode().iloc[0]
    return family, {k: v[0] if isinstance(v, list) else v for k, v in json.loads(params).items()}


MD_HEADER = """# Evaluación del modelo · protocolo único

Generado: {fecha} · {n} avisos ({grupos} grupos) · scikit-learn {sklearn}

Un solo número por modelo con el mismo protocolo: CV anidada agrupada 5×3. La familia y los
hiperparámetros se eligen en el pliegue interno, y el MAE externo mide el procedimiento que se publica.
Los errores de carga no se ajustan, pero sí se miden. Son precios de publicación, no tasaciones.

Antes había dos números para el «mismo» modelo: 402,6 (benchmark: CV anidada, objetivo log, 10
variables, la mejor de 10 combinaciones elegida sobre las mismas predicciones) y 442,7 (operativo:
una sola partición 80/20, objetivo crudo, 21 variables). No medían lo mismo, y ninguno describía el
artefacto publicado, que se reajusta con todos los datos. Este informe los reemplaza.

## MAE fuera de pliegue (USD/m², IC 95 % por grupos)

| Modelo | MAE | IC 95 % | Sin errores de carga | MdAPE | Sesgo mediano | ±20 % | ΔMAE vs comparables |
|---|---|---|---|---|---|---|---|
"""


def cut_table(label, groups):
    head = (f'\n### Procedimiento por {label.replace("_", " ")}\n\n'
            '| | n | MAE | IC 95 % | MdAPE | Sesgo mediano |\n|---|---|---|---|---|---|\n')
    return head + ''.join(f"| {key} | {s['n']} | {s['mae']} | {s['mae_ic95'][0]}–{s['mae_ic95'][1]} | "
                          f"{s['mdape_pct']} % | {s['sesgo_mediano']} |\n" for key, s in groups.items())


def calibration_line(key, c):
    warning = '; la alerta daría más falsas gangas que las prometidas' if c['anticonservadora'] else ''
    return (f"- Avisos nuevos con {key.replace('_', ' ')}: {c['proporcion']:.1%} "
            f"[{c['ic95'][0]:.1%}, {c['ic95'][1]:.1%}] (esperado {c['esperado']:.0%}{warning})\n")


def markdown(report):
    cv = report['cv_anidada']
    lines = [MD_HEADER.format(fecha=report['generado_utc'][:16], n=report['datos']['avisos'],
                              grupos=report['datos']['grupos'], sklearn=report['sklearn'])]
    for name, r in cv['modelos'].items():
        t, c = r['todos'], r['sin_errores_de_carga']
        delta = r.get('vs_referencia')
        delta_text = f"{delta['delta_mae']} [{delta['ic95'][0]}, {delta['ic95'][1]}]" if delta else '—'
        lines.append(f"| {name} | {t['mae']} | {t['mae_ic95'][0]}–{t['mae_ic95'][1]} | {c['mae']} | "
                     f"{t['mdape_pct']} % | {t['sesgo_mediano']} | {t['dentro_20_pct']:.0%} | {delta_text} |\n")
    lines.append('\nFamilia elegida por pliegue: '
                 + ', '.join(f'{k}: {v}' for k, v in cv['familia_elegida_por_pliegue'].items()) + '\n')
    lines += [cut_table(label, groups) for label, groups in cv['cortes_procedimiento'].items()]
    fwd = report['hacia_adelante']
    if 'procedimiento' in fwd:
        p, r, d = fwd['procedimiento'], fwd['referencia'], fwd['vs_referencia']
        lines.append(f"\n## Prueba hacia adelante (confirmatoria)\n\nEntrena con {fwd['entrenamiento']} avisos vistos "
                     f"antes del {fwd['corte']} y prueba con {p['n']} avisos nuevos en el mercado desde esa fecha "
                     f"(familia elegida: {fwd['familia_elegida']}).\n\n"
                     f"- Procedimiento: MAE {p['mae']} [{p['mae_ic95'][0]}, {p['mae_ic95'][1]}], sesgo mediano {p['sesgo_mediano']}\n"
                     f"- Comparables: MAE {r['mae']}\n- ΔMAE: {d['delta_mae']} [{d['ic95'][0]}, {d['ic95'][1]}]\n")
        lines += [calibration_line(key, c) for key, c in (fwd.get('calibracion_alerta') or {}).items()]
    sp = report.get('sensibilidad_espacial')
    if sp:
        lines.append(f"\n## Sensibilidad espacial\n\nMisma configuración ({sp['familia']}): MAE {sp['grupo']['mae']} con "
                     f"pliegues por grupo y {sp['celda_1km']['mae']} con pliegues por celda de ~1 km "
                     f"(optimismo {sp['optimismo_mae']} USD/m²).\n")
    return ''.join(lines)


def prepare(df):
    df = df.copy()
    df['captured_at'] = pd.to_datetime(df['captured_at'])
    df['entrena'] = df['entrena'].astype(bool) if 'entrena' in df else True
    return df


def evaluate(df, source_name, cut=None, draws=1000, spatial=True, progress=print):
    """El protocolo completo sobre un dataset: devuelve (informe, predicciones fuera de pliegue)."""
    numeric, categorical = model_features(df)
    with threadpool_limits(limits=1):
        oof = nested_cv(df, numeric, categorical, progress)
        cut = cut if cut is not None else default_cut(df)
        report = {'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'sklearn': sklearn.__version__, 'semilla': SEED, 'pliegues': [OUTER, INNER],
                  'datos': {'archivo': source_name, 'avisos': int(len(df)), 'grupos': int(df['grupo'].nunique()),
                            'errores_de_carga_fuera_del_ajuste': int((~df['entrena']).sum())},
                  'variables_numericas': numeric, 'variables_categoricas': categorical,
                  'cv_anidada': summarize_cv(oof, draws),
                  'hacia_adelante': forward_test(df, numeric, categorical, cut, draws, oof_calibration(oof, before=cut))}
        if spatial:
            family, params = most_chosen_params(oof)
            report['sensibilidad_espacial'] = {'familia': family, 'parametros': params,
                                               **spatial_sensitivity(df, numeric, categorical, family, params, draws)}
    return report, oof


def write_outputs(report, oof, report_dir, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    oof.to_csv(path_or_buf=out_dir / 'predicciones_oof.csv', index=False)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / 'evaluacion.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                                encoding='utf-8')
    (report_dir / 'evaluacion.md').write_text(markdown(report), encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--corte', help='Fecha AAAA-MM-DD de la prueba hacia adelante (por defecto, el 30 %% final)')
    parser.add_argument('--remuestreos', type=int, default=1000)
    parser.add_argument('--sin-espacial', action='store_true')
    parser.add_argument('--informe', type=Path, default=DEFAULT_REPORT)
    parser.add_argument('--salida', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    df = prepare(load_dataset(args.dataset))
    report, oof = evaluate(df, args.dataset.name, pd.Timestamp(args.corte) if args.corte else None,
                           args.remuestreos, not args.sin_espacial)
    write_outputs(report, oof, args.informe, args.salida)
    best = report['cv_anidada']['modelos']['Procedimiento publicado']['todos']
    print(f"MAE del procedimiento: {best['mae']} USD/m2 {best['mae_ic95']} · informe en {args.informe / 'evaluacion.md'}")


if __name__ == '__main__':
    main()
