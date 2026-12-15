"""Ablación por grupos de variables e ingeniería de variables candidatas, con el mismo protocolo agrupado.

    python -m entrenamiento.ablacion        # usa la familia y los parámetros que eligió `entrenamiento.evaluar`

Para cada grupo se compara el modelo completo contra el mismo modelo sin el grupo. Se usan las mismas
particiones `GroupKFold(5)` por `grupo`, y el ΔMAE se calcula apareado sobre las mismas filas, con IC del
95 % por bootstrap de grupos. La familia y los hiperparámetros quedan fijos: son los que eligió la CV
anidada, que es la que da el MAE oficial. Acá solo interesa la diferencia entre variantes.

También se informa la **importancia por permutación de grupo**. Las variables de un grupo se permutan
juntas en el pliegue de prueba, porque variables correlacionadas (barrio, latitud y longitud) se reparten
la importancia y por separado parecen prescindibles.

Una variable candidata entra solo si su ΔMAE tiene un intervalo que excluye el 0. Para el origen del
aviso, que apunta a la deriva temporal, se usa además la prueba hacia adelante.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits

from actores.analytics.src.entorno import NEIGHBOR_COLUMNS, PRECISE_PIN_M
from actores.analytics.src.entrada import derived, inputs
from entrenamiento.comparar_modelos import load_dataset
from entrenamiento.evaluar import (DEFAULT_DATASET, DEFAULT_REPORT, OUTER, POI_FIELDS, SEED, candidates,
                                   cluster_bootstrap, default_cut, model_features, with_neighbor_split)
from precio_entorno.descripcion import PRICE_FIELDS, RENT_MODEL_FIELDS
from precio_entorno.validacion_temporal import exclude_seen

GROUPS = {
    'barrio': ['neighborhood'],
    'coordenadas': ['latitude', 'longitude'],
    'barrio_y_coordenadas': ['neighborhood', 'latitude', 'longitude'],
    'unidades_mismo_edificio': ['unidades_mismo_edificio'],
    'entorno_poi': POI_FIELDS,
    'superficie_total': ['total_area_m2', 'ratio_cubierta'],
    'ratio_cubierta': ['ratio_cubierta'],
    'm2_por_ambiente': ['m2_por_ambiente'],
    'edificio': ['age_years', 'garages'],
    'rasgos_descripcion': list(PRICE_FIELDS),
    # Solo alquiler (en venta no están entre las variables y se saltean).
    'expensas_m2': ['expensas_m2'],
    'amueblado_temporario': list(RENT_MODEL_FIELDS),
}
NEW_FEATURES = {
    'pin_compartido': ('numeric', lambda d: d['pin_compartido']),
}
# Candidatas que ya calcula `with_neighbor_split` en cada partición: se prueban agregándolas juntas.
CANDIDATE_GROUPS = {'vecinos': NEIGHBOR_COLUMNS, 'precision_pin': ['pin_precision_m']}


def poi_only_precise(frame):
    """Variante: el entorno queda sin dato cuando el pin es impreciso (con 1 km de error, mide otro lugar)."""
    imprecise = frame['pin_precision_m'].gt(PRECISE_PIN_M)
    return frame.assign(**{c: frame[c].where(~imprecise) for c in POI_FIELDS if c in frame})


VARIANTS = {'entorno_solo_pin_preciso': poi_only_precise}


def fold_frames(df, splits):
    """(filas de prueba, entrenamiento apto, prueba) de cada pliegue, con las variables de vecinos calculadas
    una sola vez: dependen de la partición, no de la variante."""
    frames = []
    for a, b in splits:
        train, test = with_neighbor_split(df.iloc[a], df.iloc[b])
        frames.append((b, train[train['entrena']], test))
    return frames


def missing_pct(frame, columns):
    return {c: round(100 * float(frame[c].isna().mean()), 1) for c in columns}


def transformed(frames, transform):
    return [(b, transform(train), transform(test)) for b, train, test in frames]


def oof_errors(frames, n, numeric, categorical, estimator):
    """Errores absolutos fuera de pliegue de una variante (ajusta sin errores de carga)."""
    errors = np.empty(n)
    for b, train, test in frames:
        model = clone(estimator).fit(inputs(train, numeric, categorical), train['precio_m2'])
        errors[b] = np.abs(model.predict(inputs(test, numeric, categorical)) - test['precio_m2'].to_numpy())
    return errors


def permutation_errors(frames, n, numeric, categorical, estimator, repeats=3):
    """Errores absolutos fuera de pliegue del modelo completo, permutando cada grupo dentro del pliegue de prueba."""
    rng = np.random.default_rng(SEED)
    folds = []
    for b, train, test in frames:
        model = clone(estimator).fit(inputs(train, numeric, categorical), train['precio_m2'])
        x = inputs(test, numeric, categorical)
        folds.append((b, fold_permutations(model, x, test['precio_m2'].to_numpy(), rng, repeats)))
    return {name: assemble(name, folds, n) for name in GROUPS}


def fold_permutations(model, test, y, rng, repeats):
    return {name: permuted_error(model, test, y, present(cols, test), rng, repeats) for name, cols in GROUPS.items()}


def present(cols, frame):
    return [c for c in cols if c in frame]


def assemble(name, folds, n):
    out = np.zeros(n)
    for rows, values in folds:
        out[rows] = values[name]
    return out


def permuted_error(model, test, y, cols, rng, repeats):
    """Error absoluto medio por fila con las columnas `cols` permutadas juntas, promediado en `repeats`."""
    total = np.zeros(len(test))
    for _ in range(repeats):
        shuffled = test.copy()
        shuffled[cols] = test[cols].to_numpy()[rng.permutation(len(test))]
        total += np.abs(model.predict(shuffled) - y)
    return total / repeats


def delta(df, variant, full, draws):
    frame = pd.DataFrame({'grupo': df['grupo'].to_numpy(), 'd': variant - full})
    return {'mae': round(float(variant.mean()), 1), 'delta_mae': round(float(frame['d'].mean()), 1),
            'ic95': cluster_bootstrap(frame, 'd', draws)}


def added(numeric, cols):
    return numeric + [c for c in cols if c not in numeric]


def without(numeric, categorical, cols):
    return [c for c in numeric if c not in cols], [c for c in categorical if c not in cols]


def forward_split(df, cut):
    """Entrenamiento apto antes del corte y avisos nuevos en el mercado desde el corte, con vecinos."""
    train = df[df['captured_at'] < cut]
    test, _ = exclude_seen(df[(df['captured_at'] >= cut) & df['origen_captura'].eq('incremental')], train)
    train, test = with_neighbor_split(train, test)
    return train[train['entrena']], test


def forward_fixed(split, numeric, categorical, estimator, transform=None):
    """MAE y sesgo mediano hacia adelante con una configuración fija."""
    train, test = split
    if transform is not None:
        train, test = transform(train), transform(test)
    model = clone(estimator).fit(inputs(train, numeric, categorical), train['precio_m2'])
    err = model.predict(inputs(test, numeric, categorical)) - test['precio_m2'].to_numpy()
    return {'n': int(len(test)), 'mae': round(float(np.abs(err).mean()), 1),
            'sesgo_mediano': round(float(np.median(err)), 1)}


def run(df, family, params, draws, cut):
    numeric, categorical = model_features(df)
    df = derived(df, numeric)
    n = len(df)

    def configured(num, cat):  # el pipeline nombra sus columnas: cada variante necesita el suyo
        return clone(candidates(num, cat)[family][0]).set_params(**params)

    estimator = configured(numeric, categorical)
    frames = fold_frames(df, list(GroupKFold(OUTER).split(df, groups=df['grupo'])))
    ahead = forward_split(df, cut)
    full = oof_errors(frames, n, numeric, categorical, estimator)
    report = {'familia': family, 'parametros': params, 'mae_completo': round(float(full.mean()), 1),
              'ablacion': {}, 'permutacion_de_grupo': {}, 'candidatas': {}, 'variantes': {},
              'faltantes_pct': missing_pct(pd.concat([test for _, _, test in frames]), numeric + categorical)}
    for name, cols in GROUPS.items():
        num, cat = without(numeric, categorical, cols)
        if (num, cat) == (numeric, categorical):
            continue   # el grupo no está entre las variables de esta operación
        report['ablacion'][name] = delta(df, oof_errors(frames, n, num, cat, configured(num, cat)), full, draws)
    for name, errors in permutation_errors(frames, n, numeric, categorical, estimator).items():
        report['permutacion_de_grupo'][name] = delta(df, errors, full, draws)
    report['hacia_adelante_completo'] = forward_fixed(ahead, numeric, categorical, estimator)
    for name, (kind, build) in NEW_FEATURES.items():
        num, cat = (numeric + [name], categorical) if kind == 'numeric' else (numeric, categorical + [name])
        est = configured(num, cat)
        add = lambda frame, build=build, name=name: frame.assign(**{name: build(frame)})  # noqa: E731
        report['candidatas'][name] = {**delta(df, oof_errors(transformed(frames, add), n, num, cat, est), full, draws),
                                      'hacia_adelante': forward_fixed(ahead, num, cat, est, add)}
    for name, cols in CANDIDATE_GROUPS.items():
        num = added(numeric, cols)
        est = configured(num, categorical)
        report['candidatas'][name] = {**delta(df, oof_errors(frames, n, num, categorical, est), full, draws),
                                      'hacia_adelante': forward_fixed(ahead, num, categorical, est)}
    for name, transform in VARIANTS.items():
        report['variantes'][name] = {
            **delta(df, oof_errors(transformed(frames, transform), n, numeric, categorical, estimator), full, draws),
            'hacia_adelante': forward_fixed(ahead, numeric, categorical, estimator, transform)}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--evaluacion', type=Path, default=DEFAULT_REPORT / 'evaluacion.json')
    parser.add_argument('--remuestreos', type=int, default=1000)
    parser.add_argument('--salida', type=Path, default=DEFAULT_REPORT / 'ablacion.json')
    args = parser.parse_args(argv)
    evaluation = json.loads(args.evaluacion.read_text(encoding='utf-8'))
    spatial = evaluation['sensibilidad_espacial']
    df = load_dataset(args.dataset)
    df['captured_at'] = pd.to_datetime(df['captured_at'])
    df['entrena'] = df['entrena'].astype(bool)
    cut = pd.Timestamp(evaluation['hacia_adelante']['corte']) if 'hacia_adelante' in evaluation else default_cut(df)
    with threadpool_limits(limits=1):
        report = run(df, spatial['familia'], spatial['parametros'], args.remuestreos, cut)
    report['corte_hacia_adelante'] = str(cut)[:10]
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Ablación: MAE completo {report['mae_completo']} · informe en {args.salida}")


if __name__ == '__main__':
    main()
