"""Ciclo de reentrenamiento: con cada tirada de avisos, entrena un retador y lo compara con el modelo publicado.

    python -m entrenamiento.ciclo                       # corre solo si hay ≥ 300 avisos nuevos desde el último ciclo
    python -m entrenamiento.ciclo --minimo-nuevos 0     # fuerza la comparación
    python -m entrenamiento.ciclo --operacion alquiler  # el modelo de alquiler (campeón: data/processed/inferencia-alquiler)

Sumar muestra en cada tirada solo es correcto con estas reglas, y el ciclo las aplica todas:
- **El mismo dataset que el entrenamiento** (`dataset.assemble`): una fila por propiedad con el precio de su primera
  vista, en una ventana móvil, con el contrato de datos, el emparejador de duplicados y, en alquiler, la serie del BCRA.
  Si el contrato no se cumple, el ciclo queda en `error` con el motivo y `precio_entorno.salud` avisa.
- **Prueba hacia adelante.** El retador entrena con lo visto antes del corte y se mide con los avisos
  nuevos en el mercado de los últimos `--dias-prueba` días. El campeón (el artefacto publicado en el Actor)
  se mide con los mismos avisos, sin los que usó para ajustarse.
- **Compuerta.** Un retador queda como candidato solo si cumple cuatro condiciones:
  1. su ΔMAE contra el campeón es negativo, con un IC 95 % por bootstrap de grupos que excluye el 0;
  2. ninguna fuente con al menos 30 avisos de prueba empeora más del 10 %;
  3. la alerta no es anticonservadora: con la calibración elegida (`cv` o `reciente`, ver `entrenamiento.evaluar`),
     la proporción de avisos nuevos con p conformal ≤ 0,10 no supera el 10 % por más que su intervalo de Wilson;
  4. su rango P10–P90 cubre bien: cada cola queda dentro de ±5 puntos de lo nominal en los avisos nuevos.
- **Curva de aprendizaje** sobre la misma prueba: dice si más muestra todavía baja el error (`rinde_mas_muestra`).
- **Monitores del campeón** (los lee `precio_entorno.salud`): sesgo mediano absoluto y relativo en avisos nuevos, PSI
  de las variables clave, composición por fuente, cobertura de cada cola de su rango, errores de carga y reglas
  blandas del contrato, y (en venta) la precisión del emparejador de duplicados en etiquetas posteriores a su ajuste.

Si pasa, se reevalúa con el protocolo único sobre toda la ventana, se reajusta y se guarda en
`data/processed/inferencia/candidatos/<versión>/` (alquiler: `data/processed/inferencia-alquiler/candidatos/`).
**Nada se publica solo.** Para publicar venta, el usuario corre
`python -m precio_entorno.apify_analytics empaquetar --candidato <versión>` y después `subir`; para alquiler copia el
candidato a `data/processed/inferencia-alquiler/` y regenera `valuaciones --operacion alquiler`.
Cada corrida deja una línea en `data/local/modelos.jsonl` (con su `operacion`) y su estado en
`data/local/ciclo.json` (venta) o `data/local/ciclo-alquiler.json` (lo lee `precio_entorno.salud`).
"""

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits

from actores.analytics.src import inferencia
from actores.analytics.src.entrada import inputs
from entrenamiento import dataset as ds
from entrenamiento import entrenar, intervalos
from entrenamiento.evaluar import (SEED, alert_calibration, cluster_bootstrap, evaluate, fixed_oof_errors,
                                   model_features, prepare, quantile_params, recent_calibration, scores, select,
                                   with_neighbor_split, write_outputs)
from entrenamiento.evaluar import wilson
from entrenamiento.modelo import comparables
from precio_entorno.validacion_temporal import exclude_seen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'data/local/modelos.jsonl'
STATE = ROOT / 'data/local/ciclo.json'
WORK = ROOT / 'data/processed/ciclo'
CANDIDATES = ROOT / 'data/processed/inferencia/candidatos'
RENT_MODEL = ROOT / 'data/processed/inferencia-alquiler'
MIN_NEW = 300
TEST_DAYS = 14
SOURCE_TOLERANCE = 0.10
MIN_SOURCE_N = 30
SHARES = (0.25, 0.5, 0.75, 1.0)
PSI_FEATURES = ('precio_m2', 'covered_area', 'age_years', 'latitude', 'longitude')
QUALITY_JUMP_PTS = 2.0  # puntos porcentuales de suba de una regla de calidad entre ciclos antes de avisar


class FewNewListings(ValueError):
    """La prueba hacia adelante no tiene suficientes avisos nuevos que el campeón no haya visto. No es una falla:
    hay que esperar más capturas."""


def read_registry(path=None):
    path = path or REGISTRY
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def state_path(operation):
    """Estado del último ciclo de la operación: `ciclo.json` en venta y `ciclo-alquiler.json` en alquiler."""
    return STATE if operation == 'venta' else STATE.with_name(f'{STATE.stem}-{operation}{STATE.suffix}')


def candidates_dir(operation):
    return CANDIDATES if operation == 'venta' else RENT_MODEL / 'candidatos'


def last_cycle_end(entries, operation='venta'):
    """Hasta qué primera vista llegaba el dataset del último ciclo de la operación que comparó modelos.
    Las líneas anteriores a D4 no dicen la operación: son de venta."""
    done = [e for e in entries if e.get('estado') in ('candidato', 'rechazado')
            and e.get('operacion', 'venta') == operation]
    return pd.Timestamp(done[-1]['datos_hasta']) if done else None


def forward_split(df, days, champion):
    """Corte, entrenamiento previo y avisos nuevos posteriores, sin lo que ya vieron el retador ni el campeón."""
    new = df[df['origen_captura'] == 'incremental']
    if new.empty:
        raise ValueError('No hay avisos nuevos en el mercado para la prueba hacia adelante.')
    cut = new['captured_at'].max().normalize() - pd.Timedelta(days=days)
    train = df[df['captured_at'] < cut]
    test, exclusions = exclude_seen(new[new['captured_at'] >= cut], train)
    if champion is not None:
        seen = seen_by_champion(test, champion)
        exclusions['vistos_por_el_campeon'] = int(seen.sum())
        test = test[~seen].reset_index(drop=True)
    return cut, train, test, exclusions


def seen_by_champion(test, champion):
    """Avisos que el campeón pudo usar al ajustarse: por ID si el artefacto los guarda; si no (artefactos
    anteriores al protocolo único), todo lo visto hasta su fecha de entrenamiento."""
    ids = champion.get('ids_entrenamiento')
    if ids:
        return test['id'].isin(set(ids))
    trained = pd.Timestamp(champion['report']['fecha_utc'])
    trained = trained.tz_convert(None) if trained.tzinfo else trained
    return test['captured_at'] <= trained


def fixed_estimator(searches, chosen):
    return clone(searches[chosen].best_estimator_)


def challenger_calibration(train, numeric, categorical, estimator):
    """Residuos log fuera de pliegue del retador sobre su entrenamiento, para el p conformal."""
    fit = train[train['entrena']]
    errors = fixed_oof_errors(fit, fit['grupo'], estimator, numeric, categorical)
    pred = errors + fit['precio_m2'].to_numpy()
    return {'global': np.sort(np.log(fit['precio_m2'].to_numpy() / pred)), 'por_fuente': {}}


def challenger_alert(test, challenger, train, numeric, categorical, estimator):
    """La alerta del retador en los avisos nuevos sin errores de carga, con la calibración `cv` y la `reciente`."""
    rows = test['entrena'].astype(bool).to_numpy()
    residual = np.log(test['precio_m2'].to_numpy() / challenger)[rows]
    calibrations = {'cv': challenger_calibration(train, numeric, categorical, estimator),
                    'reciente': recent_calibration(estimator, train, numeric, categorical)}
    return alert_calibration(residual, test['agency'].to_numpy()[rows], calibrations)


def paired(test, a, b, draws):
    frame = pd.DataFrame({'grupo': test['grupo'].to_numpy(),
                          'd': np.abs(a - test['precio_m2'].to_numpy()) - np.abs(b - test['precio_m2'].to_numpy())})
    return {'delta_mae': round(float(frame['d'].mean()), 1), 'ic95': cluster_bootstrap(frame, 'd', draws)}


def by_source(test, challenger, champion):
    """MAE por fuente del retador y del campeón, y si el retador empeora más que la tolerancia."""
    y = test['precio_m2'].to_numpy()
    out = {}
    for source, rows in test.groupby('agency').indices.items():
        if len(rows) < MIN_SOURCE_N:
            continue
        mae_r, mae_c = float(np.mean(np.abs(challenger[rows] - y[rows]))), float(np.mean(np.abs(champion[rows] - y[rows])))
        out[source] = {'n': len(rows), 'mae_retador': round(mae_r, 1), 'mae_campeon': round(mae_c, 1),
                       'empeora': mae_r > (1 + SOURCE_TOLERANCE) * mae_c}
    return out


def gate(delta, sources, calibration_check, ranges=None):
    """Las cuatro condiciones de la compuerta y el resultado. Sin medición de rangos, la cuarta no se exige."""
    better = delta['ic95'][1] is not None and delta['ic95'][1] < 0
    no_source_worse = not any(s['empeora'] for s in sources.values())
    calibrated = not calibration_check['p_menor_0.10']['anticonservadora']
    covered = True if ranges is None else bool(ranges.get('dentro_de_tolerancia'))
    return {'mejora_significativa': better, 'ninguna_fuente_empeora': no_source_worse,
            'alerta_calibrada': calibrated, 'rango_calibrado': covered,
            'aprobado': bool(better and no_source_worse and calibrated and covered)}


def learning_curve(train, test, estimator, numeric, categorical, repeats=3):
    """MAE en la prueba hacia adelante entrenando con una fracción de los grupos: ¿más muestra ayuda?"""
    fit = train[train['entrena']]
    groups = fit['grupo'].unique()
    rng = np.random.default_rng(SEED)
    return [curve_point(fit, groups, share, test, estimator, numeric, categorical, rng, repeats)
            for share in SHARES]


def more_data_helps(curve):
    """¿Sumar muestra todavía baja el error? Sí si el MAE con toda la muestra queda por debajo del de 3/4 de la
    muestra en más que la variación entre repeticiones de ese punto."""
    by_share = {p['fraccion']: p for p in curve}
    full, three_quarters = by_share.get(1.0), by_share.get(0.75)
    if not full or not three_quarters:
        return None
    return bool(full['mae'] < three_quarters['mae'] - max(three_quarters['desvio'], 1e-9))


def curve_point(fit, groups, share, test, estimator, numeric, categorical, rng, repeats):
    """Las variables de vecinos se recalculan con la fracción: con menos muestra también hay menos vecinos."""
    maes = []
    y = test['precio_m2'].to_numpy()
    for _ in range(repeats if share < 1 else 1):
        keep = fit[fit['grupo'].isin(rng.choice(groups, size=int(share * len(groups)), replace=False))]
        keep, probe = with_neighbor_split(keep, test)
        model = clone(estimator).fit(inputs(keep, numeric, categorical), keep['precio_m2'])
        maes.append(float(np.mean(np.abs(model.predict(inputs(probe, numeric, categorical)) - y))))
    return {'fraccion': share, 'avisos': int(share * len(fit)), 'mae': round(float(np.mean(maes)), 1),
            'desvio': round(float(np.std(maes)), 1)}


def psi(expected, actual, bins=10):
    """Índice de estabilidad poblacional con cortes en los deciles del entrenamiento (0,1–0,25 moderada; > 0,25 alta)."""
    expected, actual = pd.Series(expected).dropna(), pd.Series(actual).dropna()
    if expected.nunique() < 2 or actual.empty:
        return None
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    e = np.histogram(expected, edges)[0] / len(expected)
    a = np.histogram(actual, edges)[0] / len(actual)
    e, a = np.clip(e, 1e-4, None), np.clip(a, 1e-4, None)
    return round(float(np.sum((a - e) * np.log(a / e))), 3)


def drift(train, test, challenger, champion):
    """Sesgo = estimación − precio publicado: negativo si el modelo subestima los avisos nuevos."""
    y = test['precio_m2'].to_numpy()
    level = float(np.median(y))
    champion_bias = float(np.median(champion - y)) if champion is not None else None
    return {
        'sesgo_mediano_retador': round(float(np.median(challenger - y)), 1),
        'sesgo_mediano_campeon': round(champion_bias, 1) if champion is not None else None,
        'sesgo_relativo_campeon': round(champion_bias / level, 4) if champion is not None and level else None,
        'precio_m2_mediano_prueba': round(level, 1),
        'psi': {c: psi(train[c], test[c]) for c in PSI_FEATURES if c in test},
        'fuentes_entrenamiento': train['agency'].value_counts(normalize=True).round(3).to_dict(),
        'fuentes_prueba': test['agency'].value_counts(normalize=True).round(3).to_dict(),
    }


def champion_coverage(predictions, y):
    """Cobertura de cada cola del rango del campeón en los avisos nuevos, solo donde muestra rango."""
    low, high = predictions.get('rango_bajo_usd_m2'), predictions.get('rango_alto_usd_m2')
    if low is None or high is None:
        return None
    shown = predictions['rango_confiable'].fillna(False).astype(bool).to_numpy() & low.notna().to_numpy()
    if shown.sum() < MIN_SOURCE_N:
        return None
    return intervalos.coverage(low.to_numpy()[shown], high.to_numpy()[shown], np.asarray(y)[shown])


def load_champion(operation='venta'):
    """El modelo publicado: el del Actor en venta; el de `inferencia-alquiler` en alquiler (no va al Actor)."""
    try:
        return inferencia.load(None if operation == 'venta' else RENT_MODEL)
    except (OSError, ValueError):
        return None


def data_quality(summary, previous=None):
    """Errores de carga y reglas blandas del contrato como proporción de los avisos, y cuáles subieron más de
    QUALITY_JUMP_PTS puntos respecto del ciclo anterior de la misma operación (una fuente que cambió su formato
    suele aparecer acá antes que en el error del modelo)."""
    n = max(int(summary.get('avisos') or 0), 1)
    flagged = (summary.get('errores_de_carga') or {}).get('fuera_del_entrenamiento', 0)
    soft = (summary.get('contrato') or {}).get('blandas') or {}
    if 'sin_cotizacion' in summary:  # alquiler: avisos en USD que la serie del BCRA no cubre
        soft = {**soft, 'sin_cotizacion': summary['sin_cotizacion']}
    shares = {'errores_de_carga': round(100 * flagged / n, 2),
              **{rule: round(100 * count / n, 2) for rule, count in soft.items() if isinstance(count, (int, float))}}
    before = ((previous or {}).get('monitores') or {}).get('calidad', {}).get('porcentajes', {})
    rises = {rule: [before[rule], pct] for rule, pct in shares.items()
             if rule in before and pct - before[rule] > QUALITY_JUMP_PTS}
    return {'porcentajes': shares, 'subas': rises}


def matcher_precision(df, bundle_path=None, labels_path=None):
    """Precisión del emparejador de duplicados en las etiquetas de personas posteriores a su ajuste.

    Es una medición sin ponderar por el diseño de la muestra: si las etiquetas nuevas vienen de la cola de pares
    dudosos, la precisión sale pesimista. Sirve para saber si hace falta reajustar, no para reemplazar el informe
    de `entrenamiento.entidades`.
    """
    import joblib

    from entrenamiento import entidades

    bundle_path, labels_path = Path(bundle_path or entidades.MATCHER), Path(labels_path or entidades.LABELS)
    if not bundle_path.exists():
        return None
    bundle = joblib.load(bundle_path)
    human = entidades.read_human(labels_path)
    since = pd.Timestamp(bundle['report']['fecha_utc'])
    known = set(df['id'])
    new = human[human['etiqueta'].isin(['mismo', 'distinto'])
                & (pd.to_datetime(human['fecha_utc'], utc=True, format='ISO8601') > since)
                & human['id_a'].isin(known) & human['id_b'].isin(known)].reset_index(drop=True)
    out = {'ajustado_utc': bundle['report']['fecha_utc'], 'etiquetas_nuevas': int(len(new)),
           'precision_objetivo': entidades.TARGET_PRECISION}
    if new.empty:
        return out
    _, features = entidades.sample_features(df, new)
    flagged = bundle['model'].predict_proba(features[bundle['features']])[:, 1] >= bundle['threshold']
    hits = int((flagged & new['etiqueta'].eq('mismo').to_numpy()).sum())
    out.update(marcados=int(flagged.sum()), aciertos=hits,
               precision=round(hits / int(flagged.sum()), 3) if flagged.any() else None,
               precision_ic95=wilson(hits, int(flagged.sum())))
    return out


def compare(df, days, champion, draws):
    """Retador contra campeón en la prueba hacia adelante: compuerta, curva de aprendizaje y deriva."""
    cut, train, test, exclusions = forward_split(df, days, champion)
    if len(test) < MIN_SOURCE_N:
        raise FewNewListings(f'Solo {len(test)} avisos nuevos para la prueba: hace falta más tiempo entre ciclos.')
    numeric, categorical = model_features(df)
    train, test = with_neighbor_split(train, test)
    with threadpool_limits(limits=1):
        chosen, model, searches = select(train, numeric, categorical)
        challenger = model.predict(inputs(test, numeric, categorical))
        champion_ranges = None
        if champion is not None:
            served = inferencia.predict(champion, test)
            reference, label = served['referencia_publicacion_usd_m2'].to_numpy(), 'campeon'
            champion_ranges = champion_coverage(served, test['precio_m2'])
        else:
            reference, label = comparables(train[train['entrena']], test)[0], 'comparables'
        estimator = fixed_estimator(searches, chosen)
        check = challenger_alert(test, challenger, train, numeric, categorical, estimator)
        sources = by_source(test, challenger, reference)
        delta = paired(test, challenger, reference, draws)
        ranges = intervalos.forward_intervals(train, test, numeric, categorical, quantile_params(searches),
                                              with_neighbor_split)
        curve = learning_curve(train, test, estimator, numeric, categorical)
        result = {
            'corte': str(cut)[:10], 'entrenamiento': int(len(train)), 'prueba': int(len(test)),
            'exclusiones': exclusions, 'familia_retador': chosen, 'contra': label,
            'retador': scores(test.assign(error=challenger - test['precio_m2']), draws),
            label: scores(test.assign(error=reference - test['precio_m2']), draws),
            'delta_mae_retador_menos_' + label: delta, 'por_fuente': sources, 'calibracion_alerta': check,
            'compuerta': gate(delta, sources, check, ranges), 'rangos_retador': ranges,
            'rangos_campeon': champion_ranges,
            'curva_de_aprendizaje': curve, 'rinde_mas_muestra': more_data_helps(curve),
            'deriva': drift(train, test, challenger, reference if champion is not None else None),
        }
    return result


def build_candidate(df, cut, draws, poi, work, operation='venta'):
    """Protocolo único sobre toda la ventana, reajuste y artefacto en `candidatos/<versión>/`."""
    report, oof = evaluate(df, 'dataset_modelo.csv', cut=cut, draws=draws, spatial=False, progress=lambda _: None)
    write_outputs(report, oof, work, work)
    bundle, model_report = entrenar.train(df, oof, report, ds.poi_references(ds.load_osm(*poi)))
    folder = candidates_dir(operation)
    staging = folder / '_nuevo'
    version = entrenar.save(bundle, model_report, staging)
    target = folder / version
    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)
    shutil.copy2(work / 'evaluacion.md', target / 'evaluacion-protocolo.md')
    return version, report['cv_anidada']['modelos']['Procedimiento publicado']['todos']


def markdown(entry):
    c = entry.get('comparacion', {})
    operation = entry.get('operacion', 'venta')
    lines = [f"# Ciclo de reentrenamiento ({operation}) · {entry['fecha_utc'][:16]}\n\n",
             f"Estado: **{entry['estado']}**"]
    if entry.get('datos'):
        lines.append(f" · {entry['datos']['avisos']} avisos hasta {entry['datos_hasta'][:10]} · "
                     f"{entry['nuevos_desde_ultimo_ciclo']} nuevos desde el último ciclo")
    lines.append('.\n' + (f"\nError: {entry['error']}\n" if entry.get('error') else '')
                 + (f"\n{entry['detalle']}\n" if entry.get('detalle') else ''))
    if c:
        g = c['compuerta']
        delta = next(v for k, v in c.items() if k.startswith('delta_mae'))
        lines.append(f"\nPrueba hacia adelante: {c['prueba']} avisos nuevos desde el {c['corte']}. Retador "
                     f"({c['familia_retador']}) MAE {c['retador']['mae']} contra {c['contra']} {c[c['contra']]['mae']}; "
                     f"ΔMAE {delta['delta_mae']} [{delta['ic95'][0]}, {delta['ic95'][1]}].\n\n"
                     f"- Mejora significativa: {yes(g['mejora_significativa'])}\n"
                     f"- Ninguna fuente empeora más del 10 %: {yes(g['ninguna_fuente_empeora'])}\n"
                     f"- Alerta calibrada: {yes(g['alerta_calibrada'])}\n"
                     f"- Rango dentro de ±5 puntos por cola: {yes(g.get('rango_calibrado', True))}\n\n"
                     "Curva de aprendizaje (MAE hacia adelante según la muestra usada):\n\n| Fracción | Avisos | MAE |\n|---|---|---|\n")
        lines += [f"| {p['fraccion']:.0%} | {p['avisos']} | {p['mae']} ± {p['desvio']} |\n" for p in c['curva_de_aprendizaje']]
        helps = c.get('rinde_mas_muestra')
        if helps is not None:
            lines.append(f"\nSumar muestra {'todavía baja' if helps else 'ya no baja'} el error.\n")
        d = c['deriva']
        lines.append(f"\nDeriva: sesgo mediano del retador {d['sesgo_mediano_retador']}, del campeón "
                     f"{d['sesgo_mediano_campeon']} ({pct(d.get('sesgo_relativo_campeon'))}); PSI {d['psi']}.\n")
        lines += coverage_lines(c.get('rangos_campeon'))
    lines += monitor_lines(entry.get('monitores') or {})
    if entry.get('candidato'):
        lines.append(f"\nCandidato `{entry['candidato']}` en `{candidates_dir(operation).relative_to(ROOT)}`.\n")
    return ''.join(lines)


def yes(flag):
    return 'sí' if flag else 'no'


def pct(value):
    return 'sin dato' if value is None else f'{100 * value:+.1f} %'


def coverage_lines(ranges):
    if not ranges:
        return []
    return [f"\nRango del campeón en avisos nuevos (n = {ranges['n']}): {100 * ranges['debajo']:.1f} % por debajo y "
            f"{100 * ranges['encima']:.1f} % por encima (esperado {100 * ranges['esperado_por_cola']:.0f} % por cola).\n"]


def monitor_lines(monitors):
    quality, matcher = monitors.get('calidad'), monitors.get('entidades')
    lines = []
    if quality:
        lines.append(f"\nCalidad de datos: {quality['porcentajes'].get('errores_de_carga')} % de errores de carga"
                     + (f"; subieron {', '.join(quality['subas'])}" if quality['subas'] else '') + '.\n')
    if matcher:
        lines.append(f"\nEmparejador de duplicados: {matcher['etiquetas_nuevas']} etiquetas posteriores a su ajuste"
                     + (f", precisión {matcher['precision']} {matcher['precision_ic95']}" if matcher.get('precision') is not None else '')
                     + '.\n')
    return lines


def record(entry, registry=None, state=None):
    registry, state = registry or REGISTRY, state or state_path(entry.get('operacion', 'venta'))
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
    state.write_text(json.dumps(entry, ensure_ascii=False, indent=1, default=str) + '\n', encoding='utf-8')


def count_fresh(df, previous_end, champion):
    """Avisos aptos posteriores al último ciclo que el campeón no usó para ajustarse. Sin ciclo previo cuenta todo
    lo que el campeón no vio: un modelo recién entrenado con todos los datos no tiene nada nuevo contra qué medirse.
    Los errores de carga no cuentan: el campeón los dejó afuera a propósito, no porque fueran nuevos."""
    fresh = df['captured_at'] > previous_end if previous_end is not None else pd.Series(True, index=df.index)
    fresh &= df['entrena'].astype(bool) if 'entrena' in df else True
    if champion is not None:
        fresh &= ~seen_by_champion(df, champion)
    return int(fresh.sum())


def previous_entry(entries, operation):
    """La última línea del registro de la operación que tuvo datos (para comparar la calidad)."""
    same = [e for e in entries if e.get('operacion', 'venta') == operation and e.get('monitores')]
    return same[-1] if same else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--operacion', choices=list(ds.OPERACIONES), default='venta')
    parser.add_argument('--base', type=Path, help='por defecto, la base real de la operación')
    parser.add_argument('--capturas', type=Path, default=ds.DEFAULT_RAW)
    parser.add_argument('--poi', type=Path, nargs='+', default=list(ds.DEFAULT_POI))
    parser.add_argument('--ventana-dias', type=int, default=ds.VENTANA_DIAS)
    parser.add_argument('--minimo-nuevos', type=int, default=MIN_NEW)
    parser.add_argument('--dias-prueba', type=int, default=TEST_DAYS)
    parser.add_argument('--remuestreos', type=int, default=1000)
    args = parser.parse_args(argv)
    now, operation = datetime.now(timezone.utc), args.operacion
    entry = {'fecha_utc': now.isoformat(timespec='seconds'), 'operacion': operation}
    try:
        frame, summary = ds.assemble(operation, args.base, args.capturas, args.poi, args.ventana_dias)
    except ValueError as error:
        # Contrato de datos incumplido, base o serie faltante: queda registrado y salud avisa.
        entry.update(estado='error', error=f'Dataset: {error}'[:300])
        record(entry)
        print(f"Ciclo ({operation}): error al armar el dataset · {error}")
        return
    df = prepare(frame)
    entries = read_registry()
    champion = load_champion(operation)
    fresh = count_fresh(df, last_cycle_end(entries, operation), champion)
    entry.update({'datos': summary, 'datos_hasta': str(df['captured_at'].max()), 'nuevos_desde_ultimo_ciclo': fresh,
                  'monitores': {'calidad': data_quality(summary, previous_entry(entries, operation))}})
    if operation == 'venta':
        entry['monitores']['entidades'] = matcher_precision(df)
    if fresh < args.minimo_nuevos:
        entry['estado'] = 'sin_cambios'
        record(entry)
        print(f'Ciclo ({operation}): {fresh} avisos nuevos (< {args.minimo_nuevos}); no se entrena.')
        return
    work = WORK / f"{now:%Y%m%d-%H%M}{'' if operation == 'venta' else '-' + operation}"
    work.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path_or_buf=work / 'dataset_modelo.csv', index=False)
    try:
        entry['campeon'] = champion.get('version') if champion else None
        entry['comparacion'] = compare(df, args.dias_prueba, champion, args.remuestreos)
        entry['estado'] = 'candidato' if entry['comparacion']['compuerta']['aprobado'] else 'rechazado'
        if entry['estado'] == 'candidato':
            version, mae = build_candidate(df, pd.Timestamp(entry['comparacion']['corte']), args.remuestreos,
                                           args.poi, work, operation)
            entry.update(candidato=version, mae_cv_candidato=mae)
    except FewNewListings as error:
        entry.update(estado='pocos_nuevos', detalle=str(error))
    except ValueError as error:
        entry.update(estado='error', error=str(error)[:300])
    (work / 'informe.md').write_text(markdown(entry), encoding='utf-8')
    record(entry)
    print(f"Ciclo ({operation}): {entry['estado']} · informe en {work / 'informe.md'}")

if __name__ == '__main__':
    main()
