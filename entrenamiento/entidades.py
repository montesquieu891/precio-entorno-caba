"""Resolución de entidades: qué avisos son el mismo inmueble, dentro de una fuente o entre fuentes.

    python -m entrenamiento.entidades muestra     # pares para etiquetar → data/local/etiquetas/muestra_pares.csv
    python -m entrenamiento.entidades dividir     # los pares obvios por regla → data/local/etiquetas/pares_reglas.csv
    python -m streamlit run etiquetar.py          # etiquetado humano: mismo inmueble / distinto / no sé
    python -m entrenamiento.entidades ajustar     # emparejador + informe → reports/datos/entidades.md

Reemplaza a `modelo.duplicate_groups`, que une avisos de fuentes distintas con el mismo barrio, ambientes,
m² redondeados y precio redondeado a miles: se pierde las copias con el precio un poco distinto y nunca
une avisos de la misma fuente. Un inmueble repetido a ambos lados de una partición infla la CV, repite
alertas e infla los conteos por barrio.

Pasos, y por qué:
1. **Bloqueo.** Solo se comparan avisos del mismo barrio, con ambientes a ±1 y cubierta a ±15 %. De ~30
   millones de pares posibles quedan ~170 mil. Un duplicado con el barrio mal cargado no se encuentra:
   es una pérdida conocida.
2. **Variables del par.** Diferencias relativas de superficie, precio y expensas; coincidencia de antigüedad,
   cocheras y rasgos; distancia entre pines **solo si los dos son precisos** (`contrato_datos.pin_precision_m`):
   con un pin redondeado a 1 km, la distancia no dice nada.
3. **Muestra estratificada para etiquetar.** Los pares se reparten en estratos según un puntaje heurístico y se
   sortea la misma cantidad en cada uno. Cada par lleva su peso (pares del estrato / pares sorteados), así la
   precisión y el recall estimados valen para todos los pares candidatos, no solo para los etiquetados.
   Un sorteo simple casi no traería duplicados; elegir solo los dudosos sesgaría la medición.
4. **Emparejador.** Regresión logística sobre las variables del par: interpretable y suficiente con ~300
   etiquetas. El umbral se elige con probabilidades fuera de pliegue para una precisión ponderada ≥ 0,95:
   unir dos inmuebles distintos es peor que dejar una copia suelta.
4b. **Quién etiqueta.** Los pares que los datos de la ficha ya resuelven (superficie o precio muy distintos, o
   todo idéntico en dos fuentes) se etiquetan por regla (`rule_label`); los dudosos, que se resuelven con fotos o
   descripción, los etiqueta una persona. Una muestra al azar de los de regla también pasa por la persona, sin
   ver la regla, y el acuerdo se informa con su IC: así se sabe cuánto se equivoca la regla.
5. **Grupos.** Componentes conexas de los pares unidos. Para cortar cadenas (A≈B, B≈C, pero A≠C) un grupo con
   superficie o precio demasiado dispares se rehace solo con los pares más seguros, y si sigue disparejo
   cada aviso queda solo.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from actores.analytics.src.entorno import PIN_EXACTO_M, SAME_PIN_M, plane
from entrenamiento.contrato_datos import PIN_PRECISO_M, pin_precision_m
from sklearn.neighbors import KDTree
from precio_entorno.descripcion import PRICE_FIELDS

ROOT = Path(__file__).resolve().parents[1]
LABELS_DIR = ROOT / 'data/local/etiquetas'
SAMPLE = LABELS_DIR / 'muestra_pares.csv'
LABELS = LABELS_DIR / 'pares.csv'
RULE_LABELS = LABELS_DIR / 'pares_reglas.csv'
AUDIT_N = 20
MATCHER = ROOT / 'data/processed/entidades/emparejador.joblib'
REPORT = ROOT / 'reports/datos'
AREA_TOLERANCE = 0.15
STRATA = (0, 0.01, 0.1, 0.3, 0.6, 1.0001)
PER_STRATUM = 60
TARGET_PRECISION = 0.95
SURE = 0.99
MAX_AREA_SPREAD = 1.25   # mayor / menor cubierta dentro de un grupo
MAX_PRICE_SPREAD = 1.20  # mayor / menor precio dentro de un grupo
FEATURES = ['misma_fuente', 'misma_ambientes', 'dif_cubierta', 'dif_total', 'dif_precio_log', 'dif_expensas',
            'dif_edad', 'misma_cocheras', 'rasgos_coinciden', 'distancia_log', 'pines_precisos']
COLUMNS = ['id', 'agency', 'neighborhood', 'rooms', 'covered_area', 'total_area_m2', 'price', 'expenses',
           'age_years', 'garages', 'latitude', 'longitude', *PRICE_FIELDS]


def prepare(df):
    """Columnas que usa el emparejador, con la precisión del pin si no viene calculada."""
    out = df.reindex(columns=COLUMNS).copy()
    out['agency'] = out['agency'].fillna(out['id'].astype(str).str.split(':', n=1).str[0])
    if 'pin_precision_m' in df:
        out['pin_precision_m'] = df['pin_precision_m']
    else:
        out['pin_precision_m'] = pin_precision_m(out['latitude'], out['longitude'])
    return out.reset_index(drop=True)


def candidate_pairs(df):
    """Pares (a, b) del mismo barrio, ambientes a ±1 y cubierta a ±15 %, cada par una sola vez."""
    left = df.add_suffix('_a')
    right = df.add_suffix('_b')
    blocks = []
    for offset in (0, 1):
        shifted = right.assign(rooms_key=right['rooms_b'] - offset)
        merged = left.assign(rooms_key=left['rooms_a']).merge(
            shifted, left_on=['neighborhood_a', 'rooms_key'], right_on=['neighborhood_b', 'rooms_key'])
        blocks.append(merged)
    pairs = pd.concat(blocks, ignore_index=True).drop(columns='rooms_key')
    pairs = pairs[pairs['id_a'] != pairs['id_b']]
    ratio = pairs['covered_area_a'] / pairs['covered_area_b']
    pairs = pairs[ratio.between(1 / (1 + AREA_TOLERANCE), 1 + AREA_TOLERANCE)]
    first = pairs['id_a'] < pairs['id_b']
    swap = {f'{c}_a': f'{c}_b' for c in df.columns} | {f'{c}_b': f'{c}_a' for c in df.columns}
    pairs = pd.concat([pairs[first], pairs[~first].rename(columns=swap)], ignore_index=True)
    return pairs.drop_duplicates(['id_a', 'id_b']).reset_index(drop=True)


def relative_gap(a, b):
    return (a - b).abs() / ((a + b) / 2)


def distance_m(lat_a, lon_a, lat_b, lon_b):
    """Distancia de gran círculo en metros."""
    p1, p2 = np.radians(lat_a), np.radians(lat_b)
    dphi, dlmb = p2 - p1, np.radians(lon_b - lon_a)
    h = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * 6_371_000 * np.arcsin(np.sqrt(h))


def agreement(pairs, fields):
    """Fracción de rasgos que coinciden entre los dos avisos, entre los que ambos informan."""
    a = pairs[[f'{f}_a' for f in fields]].to_numpy(dtype=float)
    b = pairs[[f'{f}_b' for f in fields]].to_numpy(dtype=float)
    known = ~np.isnan(a) & ~np.isnan(b)
    same = (a == b) & known
    with np.errstate(invalid='ignore', divide='ignore'):
        return pd.Series(same.sum(axis=1) / known.sum(axis=1), index=pairs.index)


def pair_features(pairs):
    """Variables de cada par; NaN donde un aviso no informa el dato."""
    precise = pairs['pin_precision_m_a'].le(PIN_PRECISO_M) & pairs['pin_precision_m_b'].le(PIN_PRECISO_M)
    distance = distance_m(pairs['latitude_a'], pairs['longitude_a'], pairs['latitude_b'], pairs['longitude_b'])
    garages = pairs['garages_a'].eq(pairs['garages_b']).astype(float)
    return pd.DataFrame({
        'misma_fuente': pairs['agency_a'].eq(pairs['agency_b']).astype(float),
        'misma_ambientes': pairs['rooms_a'].eq(pairs['rooms_b']).astype(float),
        'dif_cubierta': relative_gap(pairs['covered_area_a'], pairs['covered_area_b']),
        'dif_total': relative_gap(pairs['total_area_m2_a'], pairs['total_area_m2_b']),
        'dif_precio_log': np.log(pairs['price_a'] / pairs['price_b']).abs(),
        'dif_expensas': relative_gap(pairs['expenses_a'], pairs['expenses_b']),
        'dif_edad': (pairs['age_years_a'] - pairs['age_years_b']).abs(),
        'misma_cocheras': garages.where(pairs['garages_a'].notna() & pairs['garages_b'].notna()),
        'rasgos_coinciden': agreement(pairs, PRICE_FIELDS),
        'distancia_log': np.log1p(distance.where(precise)),
        'pines_precisos': precise.astype(float),
    }, index=pairs.index)


def heuristic_score(features):
    """Puntaje 0–1 para estratificar la muestra: alto si superficie, precio y pin coinciden."""
    place = np.exp(-np.expm1(features['distancia_log'].fillna(np.log1p(150))) / 150)
    return (np.exp(-features['dif_precio_log'] / 0.03) * np.exp(-features['dif_cubierta'] / 0.05) * place)


def stratified_sample(pairs, features, per_stratum=PER_STRATUM, seed=0):
    """Pares para etiquetar, `per_stratum` por estrato del puntaje, con su peso de diseño."""
    frame = pairs[['id_a', 'id_b']].copy()
    frame['estrato'] = pd.cut(heuristic_score(features), STRATA, labels=False, right=False)
    sizes = frame['estrato'].value_counts()
    sample = frame.sample(frac=1, random_state=seed).groupby('estrato').head(per_stratum)
    sample['peso'] = sample['estrato'].map(sizes) / sample['estrato'].map(sample['estrato'].value_counts())
    return sample.sample(frac=1, random_state=seed).reset_index(drop=True)


def sample_features(df, sample):
    """Variables de los pares de la muestra (en su orden), armadas desde el dataset."""
    rows = prepare(df).drop_duplicates('id').set_index('id', drop=False)
    pairs = pd.concat([rows.loc[sample['id_a']].add_suffix('_a').reset_index(drop=True),
                       rows.loc[sample['id_b']].add_suffix('_b').reset_index(drop=True)], axis=1)
    return pairs, pair_features(pairs)


def rule_label(features):
    """'distinto', 'mismo' o None (dudoso) según lo que la ficha ya resuelve, con el motivo.

    Distinto: cubierta a más de 5 %, precio a más de 25 %, o ambientes o antigüedad distintos junto con
    superficie o precio que tampoco coinciden (los portales a veces cuentan distinto los ambientes, y la
    antigüedad viene mal cargada, así que solas no alcanzan). Mismo: dos fuentes distintas con los mismos
    ambientes, la misma cubierta y total (≤ 1 % y ≤ 2 %), el precio a menos de 5 % y la antigüedad a 5 años o
    menos (o sin informar).
    """
    f = features
    loose = f['dif_cubierta'].gt(0.02) | f['dif_precio_log'].gt(0.10)
    reasons = pd.DataFrame({
        'cubierta a más de 5 %': f['dif_cubierta'].gt(0.05),
        'precio a más de 25 %': f['dif_precio_log'].gt(np.log(1.25)),
        'ambientes distintos y superficie o precio que no coinciden': f['misma_ambientes'].eq(0) & loose,
        'antigüedad a más de 5 años y superficie o precio que no coinciden': f['dif_edad'].gt(5) & loose,
    })
    distinct = reasons.any(axis=1)
    same = (~distinct & f['misma_fuente'].eq(0) & f['misma_ambientes'].eq(1) & f['dif_cubierta'].le(0.01)
            & f['dif_total'].fillna(0).le(0.02) & f['dif_precio_log'].le(np.log(1.05)) & ~f['dif_edad'].gt(5))
    label = pd.Series(np.select([distinct, same], ['distinto', 'mismo'], ''), index=f.index).replace('', None)
    reason = reasons.idxmax(axis=1).where(distinct, 'dos fuentes con ambientes, superficie y precio iguales')
    return label, reason.where(label.notna(), None)


def hint(features):
    """Pista para un par dudoso: qué coincide y qué no, y hacia dónde inclina el puntaje. No decide."""
    f = features
    lean = np.where(heuristic_score(f).ge(0.3), 'probablemente el mismo', 'probablemente distintos')
    distance = np.expm1(f['distancia_log']).round()
    place = np.where(f['pines_precisos'].eq(1), 'pines a ' + distance.astype('Int64').astype(str) + ' m',
                     'algún pin impreciso')
    source = np.where(f['misma_fuente'].eq(1), 'misma fuente', 'fuentes distintas')
    return pd.Series(lean + ' · cubierta a ' + (100 * f['dif_cubierta']).round(1).astype(str) + ' %, precio a '
                     + (100 * np.expm1(f['dif_precio_log'])).round(1).astype(str) + ' %, ' + source + ', ' + place,
                     index=f.index)


def split(df, sample, audit_n=AUDIT_N, seed=0):
    """Etiquetas por regla de la muestra, con `audit_n` de ellas sorteadas para que las revise una persona."""
    _, features = sample_features(df, sample)
    label, reason = rule_label(features)
    out = sample[['id_a', 'id_b']].assign(etiqueta=label.to_numpy(), motivo=reason.to_numpy()).dropna(subset=['etiqueta'])
    audited = out.sample(n=min(audit_n, len(out)), random_state=seed).index
    return out.assign(auditar=out.index.isin(audited)).reset_index(drop=True)


def human_queue(sample, rules):
    """Pares que ve la persona: los dudosos y la auditoría de los de regla."""
    settled = rules.loc[~rules['auditar'], ['id_a', 'id_b']]
    keys = set(zip(settled['id_a'], settled['id_b']))
    return sample[[(a, b) not in keys for a, b in zip(sample['id_a'], sample['id_b'])]]


def audit(rules, human):
    """Acuerdo entre la regla y la persona en los pares auditados que la persona resolvió (sin «no sé»)."""
    from entrenamiento.evaluar import wilson  # import diferido: evaluar arrastra todo el modelo

    checked = rules[rules['auditar']].merge(human[['id_a', 'id_b', 'etiqueta']], on=['id_a', 'id_b'],
                                            suffixes=('_regla', '_persona'))
    checked = checked[checked['etiqueta_persona'].isin(['mismo', 'distinto'])]
    agree = int(checked['etiqueta_regla'].eq(checked['etiqueta_persona']).sum())
    errors = checked.loc[checked['etiqueta_regla'].ne(checked['etiqueta_persona']), ['id_a', 'id_b', 'motivo']]
    return {'n': len(checked), 'acuerdos': agree, 'acuerdo': agree / len(checked) if len(checked) else None,
            'ic95': list(wilson(agree, len(checked))) if len(checked) else None,
            'desacuerdos': errors.to_dict('records')}


def undecided(sample, human):
    """«No sé» por motivo y por estrato. Si se concentran en un estrato, la precisión y el recall de ese
    estrato salen de menos pares (IC más anchos) y pueden estar sesgados: los pares que no se pudieron decidir
    no son una muestra al azar de los del estrato."""
    merged = sample.merge(human, on=['id_a', 'id_b'])
    unsure = merged[merged['etiqueta'].isin(['no_se', 'no_se_caido'])]
    return {'total': len(unsure), 'por_motivo': unsure['etiqueta'].value_counts().to_dict(),
            'por_estrato': {int(k): int(v) for k, v in unsure['estrato'].value_counts().sort_index().items()}}


def read_human(labels_path=LABELS):
    if not Path(labels_path).exists():
        return pd.DataFrame(columns=['id_a', 'id_b', 'etiqueta', 'fecha_utc'])
    return pd.read_csv(labels_path).drop_duplicates(['id_a', 'id_b'], keep='last')


def read_labels(sample_path=SAMPLE, labels_path=LABELS, rules_path=RULE_LABELS):
    """Muestra con su etiqueta: 1 mismo inmueble, 0 distinto, y quién la puso (`persona` o `regla`).

    La etiqueta de la persona gana sobre la de la regla (pares auditados). Los «no sé» y los pendientes
    quedan afuera.
    """
    sample = pd.read_csv(sample_path)
    labels = read_human(labels_path)[['id_a', 'id_b', 'etiqueta']].assign(etiquetador='persona')
    if Path(rules_path).exists():
        rules = pd.read_csv(rules_path)[['id_a', 'id_b', 'etiqueta']].assign(etiquetador='regla')
        labels = pd.concat([rules, labels]).drop_duplicates(['id_a', 'id_b'], keep='last')
    merged = sample.merge(labels, on=['id_a', 'id_b'])
    merged = merged[merged['etiqueta'].isin(['mismo', 'distinto'])]
    return merged.assign(y=merged['etiqueta'].eq('mismo').astype(int)).reset_index(drop=True)


def matcher():
    return make_pipeline(SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True), StandardScaler(),
                         LogisticRegression(C=1.0, max_iter=1000))


def weighted_rates(y, predicted, weight):
    """Precisión y recall ponderados por el peso de diseño de cada par."""
    y, predicted, weight = (np.asarray(v) for v in (y, predicted, weight))
    hits = (weight * (predicted & (y == 1))).sum()
    flagged, positives = (weight * predicted).sum(), (weight * (y == 1)).sum()
    return {'precision': hits / flagged if flagged else np.nan, 'recall': hits / positives if positives else np.nan}


def choose_threshold(probability, y, weight, target=TARGET_PRECISION):
    """El umbral más bajo con precisión ponderada ≥ objetivo (el que más recall deja); 1 si ninguno llega."""
    candidates = np.unique(probability)[::-1]
    rates = pd.DataFrame([weighted_rates(y, probability >= t, weight) for t in candidates], index=candidates)
    ok = rates[rates['precision'] >= target]
    return (float(ok.index.min()) if len(ok) else 1.0), rates


def bootstrap_rates(labeled, predicted, draws=1000, seed=0):
    """IC 95 % de precisión y recall remuestreando pares dentro de cada estrato."""
    frame = labeled.assign(pred=np.asarray(predicted, dtype=bool))
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(draws):
        boot = frame.groupby('estrato', group_keys=False).sample(frac=1, replace=True,
                                                                  random_state=int(rng.integers(2**31)))
        out.append(weighted_rates(boot['y'], boot['pred'], boot['peso']))
    rates = pd.DataFrame(out)
    return {k: [float(rates[k].quantile(0.025)), float(rates[k].quantile(0.975))] for k in rates}


def rate_gap(frame):
    a = weighted_rates(frame['y'], frame['first'], frame['peso'])
    b = weighted_rates(frame['y'], frame['second'], frame['peso'])
    return {'precision': a['precision'] - b['precision'], 'recall': a['recall'] - b['recall']}


def paired_difference(labeled, first, second, draws=1000, seed=0):
    """IC 95 % de (precisión, recall) de `first` menos los de `second`, con los mismos remuestreos por estrato."""
    frame = labeled.assign(first=np.asarray(first, dtype=bool), second=np.asarray(second, dtype=bool))
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(draws):
        boot = frame.groupby('estrato', group_keys=False).sample(frac=1, replace=True,
                                                                  random_state=int(rng.integers(2**31)))
        out.append(rate_gap(boot))
    diffs = pd.DataFrame(out)
    return {k: [float(diffs[k].quantile(0.025)), float(diffs[k].quantile(0.975))] for k in diffs}


def rule_prediction(pairs):
    """Lo que habría unido la regla anterior (`modelo.duplicate_groups`): fuentes distintas y misma clave."""
    same_key = (pairs['rooms_a'].eq(pairs['rooms_b'])
                & pairs['covered_area_a'].round().eq(pairs['covered_area_b'].round())
                & pairs['price_a'].round(-3).eq(pairs['price_b'].round(-3)))
    return (same_key & pairs['agency_a'].ne(pairs['agency_b'])).to_numpy()


def fit(df, labeled, seed=0):
    """Emparejador ajustado, umbral y medición contra la regla anterior sobre la muestra etiquetada."""
    rows = prepare(df)
    pairs = candidate_pairs(rows)
    keyed = labeled.merge(pairs, on=['id_a', 'id_b'], how='inner')
    X, y = pair_features(keyed)[FEATURES], keyed['y'].to_numpy()
    if min(np.bincount(y, minlength=2)) < 5:
        raise ValueError('Hacen falta al menos 5 pares de cada clase («mismo» y «distinto») para ajustar.')
    folds = StratifiedKFold(n_splits=min(5, int(np.bincount(y).min())), shuffle=True, random_state=seed)
    oof = cross_val_predict(matcher(), X, y, cv=folds, method='predict_proba')[:, 1]
    threshold, _ = choose_threshold(oof, y, keyed['peso'])
    model = matcher().fit(X, y)
    rule = rule_prediction(keyed)
    measured = {
        'emparejador': {**weighted_rates(y, oof >= threshold, keyed['peso']),
                        'ic95': bootstrap_rates(keyed, oof >= threshold, seed=seed)},
        'regla_anterior': {**weighted_rates(y, rule, keyed['peso']), 'ic95': bootstrap_rates(keyed, rule, seed=seed)},
        'diferencia_ic95': paired_difference(keyed, oof >= threshold, rule, seed=seed),
    }
    coefficients = model[-1].coef_[0][:len(FEATURES)]
    report = {
        'pares_candidatos': len(pairs), 'etiquetados': len(keyed), 'positivos': int(y.sum()),
        'etiquetador': keyed['etiquetador'].value_counts().to_dict() if 'etiquetador' in keyed else {},
        'umbral': threshold, 'precision_objetivo': TARGET_PRECISION, 'medicion': measured,
        'coeficientes_estandarizados': dict(zip(FEATURES, np.round(coefficients, 3).tolist())),
        'fecha_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    return {'model': model, 'threshold': threshold, 'features': FEATURES, 'report': report}


def components(ids, edges):
    """Etiqueta de componente conexa de cada id, dados los pares unidos (id_a, id_b)."""
    index = pd.Series(np.arange(len(ids)), index=ids)
    a, b = index[edges['id_a']].to_numpy(), index[edges['id_b']].to_numpy()
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(ids), len(ids)))
    return pd.Series(connected_components(graph, directed=False)[1], index=ids)


def spread_too_wide(rows, labels):
    """Componentes cuya cubierta o precio varían más de lo que admite un mismo inmueble."""
    grouped = rows.assign(comp=labels.to_numpy()).groupby('comp')
    area = grouped['covered_area'].max() / grouped['covered_area'].min()
    price = grouped['price'].max() / grouped['price'].min()
    return set(area.index[(area > MAX_AREA_SPREAD) | (price > MAX_PRICE_SPREAD)])


def group_ids(df, bundle):
    """`inmueble_id` de cada aviso de `df` (en su orden), con el emparejador ajustado."""
    rows = prepare(df)
    pairs = candidate_pairs(rows)
    if len(pairs):
        pairs['p'] = bundle['model'].predict_proba(pair_features(pairs)[bundle['features']])[:, 1]
    else:
        pairs['p'] = pd.Series(dtype=float)
    ids = rows['id'].to_numpy()
    first = components(ids, pairs[pairs['p'] >= bundle['threshold']])
    in_wide = first.isin(spread_too_wide(rows, first)).to_numpy()
    sure = pairs[(pairs['p'] >= max(SURE, bundle['threshold']))
                 & pairs['id_a'].isin(ids[in_wide]) & pairs['id_b'].isin(ids[in_wide])]
    second = components(ids, sure)
    still = second.isin(spread_too_wide(rows[in_wide], second[in_wide])).to_numpy()
    label = np.where(in_wide, 'b' + second.astype(str), 'a' + first.astype(str))
    label = np.where(in_wide & still, 'solo:' + rows['id'], label)
    anchor = rows.groupby(label)['id'].transform('min')
    return ('inm:' + anchor).to_numpy()


def markdown(report):
    m = report['medicion']
    def line(name, r):
        return (f"| {name} | {r['precision']:.3f} [{r['ic95']['precision'][0]:.3f}–{r['ic95']['precision'][1]:.3f}] | "
                f"{r['recall']:.3f} [{r['ic95']['recall'][0]:.3f}–{r['ic95']['recall'][1]:.3f}] |")
    lines = ['# Resolución de entidades', '', f"Generado {report['fecha_utc']}.", '',
             f"{report['pares_candidatos']} pares candidatos; {report['etiquetados']} etiquetados "
             f"({report['positivos']} el mismo inmueble). Umbral {report['umbral']:.3f}, elegido fuera de pliegue "
             f"para precisión ≥ {report['precision_objetivo']}.", '',
             *labeler_lines(report),
             'Precisión y recall ponderados por el diseño de la muestra (valen para todos los pares candidatos):', '',
             '| Método | Precisión [IC 95 %] | Recall [IC 95 %] |', '|---|---|---|',
             line('Emparejador', m['emparejador']), line('Regla anterior', m['regla_anterior']), '',
             *difference_lines(m), '',
             '## Coeficientes estandarizados', '',
             *(f'- `{k}`: {v:+.3f}' for k, v in report['coeficientes_estandarizados'].items()), '']
    return '\n'.join(lines)


def difference_lines(m):
    d = m.get('diferencia_ic95')
    if not d:
        return []
    gap = {k: m['emparejador'][k] - m['regla_anterior'][k] for k in d}
    return [f"Emparejador menos regla, apareado (mismos remuestreos): precisión {gap['precision']:+.3f} "
            f"[{d['precision'][0]:+.3f}; {d['precision'][1]:+.3f}], recall {gap['recall']:+.3f} "
            f"[{d['recall'][0]:+.3f}; {d['recall'][1]:+.3f}]. Un IC que incluye el 0 es una diferencia no "
            "demostrada."]


def labeler_lines(report):
    who = report.get('etiquetador') or {}
    a = report.get('auditoria_regla') or {}
    u = report.get('sin_decidir') or {}
    lines = [f"Etiquetas: {who.get('persona', 0)} de una persona (pares dudosos, con fotos y descripción) y "
             f"{who.get('regla', 0)} por regla (`rule_label`: pares que la ficha ya resuelve).", '']
    if a.get('n'):
        lines += [f"Auditoría de la regla: una persona revisó {a['n']} pares de regla sorteados, sin ver la regla, y "
                  f"coincidió en {a['acuerdos']} ({a['acuerdo']:.0%}, IC 95 % {a['ic95'][0]:.0%}–{a['ic95'][1]:.0%}).", '']
    if u.get('total'):
        lines += [f"Sin decidir: {u['total']} pares ({u['por_motivo'].get('no_se_caido', 0)} porque la ficha ya no "
                  f"estaba publicada). Por estrato: {u['por_estrato']}. Quedan afuera del ajuste y de la medición.", '']
    return lines


def load_dataset(path):
    return pd.read_csv(path)


def main(argv=None):
    from entrenamiento.dataset import DEFAULT_OUT  # import diferido: dataset importa este módulo

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('accion', choices=['muestra', 'dividir', 'ajustar'])
    parser.add_argument('--dataset', type=Path, default=DEFAULT_OUT / 'dataset_modelo.csv')
    parser.add_argument('--por-estrato', type=int, default=PER_STRATUM)
    parser.add_argument('--semilla', type=int, default=0)
    args = parser.parse_args(argv)
    df = load_dataset(args.dataset)
    if args.accion == 'muestra':
        rows = prepare(df)
        pairs = candidate_pairs(rows)
        sample = stratified_sample(pairs, pair_features(pairs), args.por_estrato, args.semilla)
        if SAMPLE.exists():
            parser.exit(1, f'Ya hay una muestra en {SAMPLE}: borrala a mano si querés sortear otra.\n')
        LABELS_DIR.mkdir(parents=True, exist_ok=True)
        sample.to_csv(SAMPLE, index=False)
        print(f'{len(pairs)} pares candidatos; {len(sample)} para etiquetar en {SAMPLE}')
        print(sample.groupby('estrato')['peso'].agg(['count', 'first']).to_string())
        return
    if args.accion == 'dividir':
        if RULE_LABELS.exists():
            parser.exit(1, f'Ya hay etiquetas por regla en {RULE_LABELS}: borralas a mano si querés rehacerlas.\n')
        rules = split(df, pd.read_csv(SAMPLE), seed=args.semilla)
        rules.to_csv(RULE_LABELS, index=False)
        queue = human_queue(pd.read_csv(SAMPLE), rules)
        print(f"{len(rules)} pares por regla ({rules['etiqueta'].value_counts().to_dict()}); "
              f"{len(queue)} para la persona ({int(rules['auditar'].sum())} de auditoría)")
        return
    if not LABELS.exists():
        parser.exit(1, f'Todavía no hay etiquetas en {LABELS}. Corré `python -m streamlit run etiquetar.py`.\n')
    bundle = fit(df, read_labels())
    if RULE_LABELS.exists():
        bundle['report']['auditoria_regla'] = audit(pd.read_csv(RULE_LABELS), read_human())
    bundle['report']['sin_decidir'] = undecided(pd.read_csv(SAMPLE), read_human())
    MATCHER.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MATCHER)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / 'entidades.json').write_text(json.dumps(bundle['report'], ensure_ascii=False, indent=2) + '\n',
                                           encoding='utf-8')
    (REPORT / 'entidades.md').write_text(markdown(bundle['report']), encoding='utf-8')
    m = bundle['report']['medicion']
    print(f"Umbral {bundle['threshold']:.3f}. Emparejador: precision {m['emparejador']['precision']:.3f}, "
          f"recall {m['emparejador']['recall']:.3f}. Regla anterior: precision {m['regla_anterior']['precision']:.3f}, "
          f"recall {m['regla_anterior']['recall']:.3f}. Informe en {REPORT / 'entidades.md'}")


if __name__ == '__main__':
    main()


def building_ids(df):
    """Edificio de cada aviso: componentes de pines exactos (≤ 15 m) a menos de 10 m entre sí.

    Un aviso sin pin exacto queda como su propio edificio: con un pin redondeado no se puede saber.
    """
    ids = df['id'].astype(str).to_numpy()
    precision = df['pin_precision_m'] if 'pin_precision_m' in df else pin_precision_m(df['latitude'], df['longitude'])
    ok = (df['latitude'].notna() & df['longitude'].notna() & precision.le(PIN_EXACTO_M)).to_numpy()
    out = np.array(['ed:' + i for i in ids], dtype=object)
    if ok.sum() < 2:
        return out
    xy = plane(df['latitude'].to_numpy()[ok], df['longitude'].to_numpy()[ok])
    near = KDTree(xy).query_radius(xy, SAME_PIN_M)
    a = np.repeat(np.arange(len(near)), [len(n) for n in near])
    graph = coo_matrix((np.ones(len(a)), (a, np.concatenate(near))), shape=(len(xy), len(xy)))
    labels = connected_components(graph, directed=False)[1]
    anchor = pd.Series(ids[ok]).groupby(labels).transform('min').to_numpy()
    out[ok] = 'ed:' + anchor
    return out


def units_in_building(df, buildings):
    """Avisos del mismo edificio vistos hasta el día de cada uno, contando el propio (NaN sin pin exacto)."""
    day = pd.to_datetime(df['captured_at']).dt.normalize()
    counts = day.groupby(np.asarray(buildings)).rank(method='max')
    exact = df['pin_precision_m'].le(PIN_EXACTO_M) & df['latitude'].notna() & df['longitude'].notna()
    return counts.where(exact)


def partition_blocks(units, buildings):
    """Bloque de partición: une las copias de un inmueble y las unidades de un mismo edificio."""
    a, b = pd.factorize(pd.Series(units))[0], pd.factorize(pd.Series(buildings))[0] + len(set(units))
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(b.max() + 1, b.max() + 1))
    labels = connected_components(graph, directed=False)[1][a]
    names = pd.Series(np.asarray(units, dtype=object)).groupby(labels).transform('min')
    return ('blq:' + names.astype(str)).to_numpy()
