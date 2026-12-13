"""Ciclo de reentrenamiento: con cada tirada de avisos, entrena un retador y lo compara con el modelo publicado.

    python -m entrenamiento.ciclo                       # corre solo si hay ≥ 300 avisos nuevos desde el último ciclo
    python -m entrenamiento.ciclo --minimo-nuevos 0     # fuerza la comparación

Sumar muestra en cada tirada solo es correcto con estas reglas, y el ciclo las aplica todas:
- **Una fila por propiedad** con el precio de su primera vista (`entrenamiento.dataset`), en una ventana móvil.
- **Prueba hacia adelante.** El retador entrena con lo visto antes del corte y se mide con los avisos
  nuevos en el mercado de los últimos `--dias-prueba` días. El campeón (el artefacto publicado en el Actor)
  se mide con los mismos avisos, sin los que usó para ajustarse.
- **Compuerta.** Un retador queda como candidato solo si cumple tres condiciones:
  1. su ΔMAE contra el campeón es negativo, con un IC 95 % por bootstrap de grupos que excluye el 0;
  2. ninguna fuente con al menos 30 avisos de prueba empeora más del 10 %;
  3. la alerta no es anticonservadora: la proporción de avisos nuevos con p conformal ≤ 0,10 no supera
     el 10 % por más que su intervalo de Wilson.
- **Curva de aprendizaje** sobre la misma prueba: dice si más muestra todavía baja el error.
- **Deriva:** sesgo mediano en avisos nuevos, PSI de las variables clave y composición por fuente.

Si pasa, se reevalúa con el protocolo único sobre toda la ventana, se reajusta y se guarda en
`data/processed/inferencia/candidatos/<versión>/`. **Nada se publica solo.** Para publicar, el usuario corre
`python -m precio_entorno.apify_analytics empaquetar --candidato <versión>` y después `subir`.
Cada corrida deja una línea en `data/local/modelos.jsonl` y su estado en `data/local/ciclo.json` (lo lee
`precio_entorno.salud`).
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
                                   model_features, prepare, quantile_params, scores, select, with_neighbor_split,
                                   write_outputs)
from entrenamiento.modelo import comparables, load_osm
from precio_entorno.validacion_temporal import exclude_seen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'data/local/modelos.jsonl'
STATE = ROOT / 'data/local/ciclo.json'
WORK = ROOT / 'data/processed/ciclo'
CANDIDATES = ROOT / 'data/processed/inferencia/candidatos'
MIN_NEW = 300
TEST_DAYS = 14
SOURCE_TOLERANCE = 0.10
MIN_SOURCE_N = 30
SHARES = (0.25, 0.5, 0.75, 1.0)
PSI_FEATURES = ('precio_m2', 'covered_area', 'age_years', 'latitude', 'longitude')


def read_registry(path=None):
    path = path or REGISTRY
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def last_cycle_end(entries):
    """Hasta qué primera vista llegaba el dataset del último ciclo que comparó modelos."""
    done = [e for e in entries if e.get('estado') in ('candidato', 'rechazado')]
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


def gate(delta, sources, calibration_check):
    """Las tres condiciones de la compuerta y el resultado."""
    better = delta['ic95'][1] is not None and delta['ic95'][1] < 0
    no_source_worse = not any(s['empeora'] for s in sources.values())
    calibrated = not calibration_check['p_menor_0.10']['anticonservadora']
    return {'mejora_significativa': better, 'ninguna_fuente_empeora': no_source_worse,
            'alerta_calibrada': calibrated, 'aprobado': bool(better and no_source_worse and calibrated)}


def learning_curve(train, test, estimator, numeric, categorical, repeats=3):
    """MAE en la prueba hacia adelante entrenando con una fracción de los grupos: ¿más muestra ayuda?"""
    fit = train[train['entrena']]
    groups = fit['grupo'].unique()
    rng = np.random.default_rng(SEED)
    return [curve_point(fit, groups, share, test, estimator, numeric, categorical, rng, repeats)
            for share in SHARES]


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
    y = test['precio_m2'].to_numpy()
    return {
        'sesgo_mediano_retador': round(float(np.median(challenger - y)), 1),
        'sesgo_mediano_campeon': round(float(np.median(champion - y)), 1) if champion is not None else None,
        'psi': {c: psi(train[c], test[c]) for c in PSI_FEATURES if c in test},
        'fuentes_entrenamiento': train['agency'].value_counts(normalize=True).round(3).to_dict(),
        'fuentes_prueba': test['agency'].value_counts(normalize=True).round(3).to_dict(),
    }


def load_champion():
    try:
        return inferencia.load()
    except (OSError, ValueError):
        return None


def compare(df, days, champion, draws):
    """Retador contra campeón en la prueba hacia adelante: compuerta, curva de aprendizaje y deriva."""
    cut, train, test, exclusions = forward_split(df, days, champion)
    if len(test) < MIN_SOURCE_N:
        raise ValueError(f'Solo {len(test)} avisos nuevos para la prueba: hace falta más tiempo entre ciclos.')
    numeric, categorical = model_features(df)
    train, test = with_neighbor_split(train, test)
    with threadpool_limits(limits=1):
        chosen, model, searches = select(train, numeric, categorical)
        challenger = model.predict(inputs(test, numeric, categorical))
        if champion is not None:
            reference, label = inferencia.predict(champion, test)['referencia_publicacion_usd_m2'].to_numpy(), 'campeon'
        else:
            reference, label = comparables(train[train['entrena']], test)[0], 'comparables'
        estimator = fixed_estimator(searches, chosen)
        check = alert_calibration(np.log(test['precio_m2'].to_numpy() / challenger), test['agency'],
                                  challenger_calibration(train, numeric, categorical, estimator))
        sources = by_source(test, challenger, reference)
        delta = paired(test, challenger, reference, draws)
        result = {
            'corte': str(cut)[:10], 'entrenamiento': int(len(train)), 'prueba': int(len(test)),
            'exclusiones': exclusions, 'familia_retador': chosen, 'contra': label,
            'retador': scores(test.assign(error=challenger - test['precio_m2']), draws),
            label: scores(test.assign(error=reference - test['precio_m2']), draws),
            'delta_mae_retador_menos_' + label: delta, 'por_fuente': sources, 'calibracion_alerta': check,
            'compuerta': gate(delta, sources, check),
            'rangos_retador': intervalos.forward_intervals(train, test, numeric, categorical,
                                                           quantile_params(searches), with_neighbor_split),
            'curva_de_aprendizaje': learning_curve(train, test, estimator, numeric, categorical),
            'deriva': drift(train, test, challenger, reference if champion is not None else None),
        }
    return result


def build_candidate(df, cut, draws, poi, work):
    """Protocolo único sobre toda la ventana, reajuste y artefacto en `candidatos/<versión>/`."""
    report, oof = evaluate(df, 'dataset_modelo.csv', cut=cut, draws=draws, spatial=False, progress=lambda _: None)
    write_outputs(report, oof, work, work)
    bundle, model_report = entrenar.train(df, oof, report, ds.poi_references(load_osm(*poi)))
    staging = CANDIDATES / '_nuevo'
    version = entrenar.save(bundle, model_report, staging)
    target = CANDIDATES / version
    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)
    shutil.copy2(work / 'evaluacion.md', target / 'evaluacion-protocolo.md')
    return version, report['cv_anidada']['modelos']['Procedimiento publicado']['todos']


def markdown(entry):
    c = entry.get('comparacion', {})
    lines = [f"# Ciclo de reentrenamiento · {entry['fecha_utc'][:16]}\n\n",
             f"Estado: **{entry['estado']}** · {entry['datos']['avisos']} avisos hasta {entry['datos_hasta'][:10]} · "
             f"{entry['nuevos_desde_ultimo_ciclo']} nuevos desde el último ciclo.\n"]
    if c:
        g = c['compuerta']
        delta = next(v for k, v in c.items() if k.startswith('delta_mae'))
        lines.append(f"\nPrueba hacia adelante: {c['prueba']} avisos nuevos desde el {c['corte']}. Retador "
                     f"({c['familia_retador']}) MAE {c['retador']['mae']} contra {c['contra']} {c[c['contra']]['mae']}; "
                     f"ΔMAE {delta['delta_mae']} [{delta['ic95'][0]}, {delta['ic95'][1]}].\n\n"
                     f"- Mejora significativa: {'sí' if g['mejora_significativa'] else 'no'}\n"
                     f"- Ninguna fuente empeora más del 10 %: {'sí' if g['ninguna_fuente_empeora'] else 'no'}\n"
                     f"- Alerta calibrada: {'sí' if g['alerta_calibrada'] else 'no'}\n\n"
                     "Curva de aprendizaje (MAE hacia adelante según la muestra usada):\n\n| Fracción | Avisos | MAE |\n|---|---|---|\n")
        lines += [f"| {p['fraccion']:.0%} | {p['avisos']} | {p['mae']} ± {p['desvio']} |\n" for p in c['curva_de_aprendizaje']]
        d = c['deriva']
        lines.append(f"\nDeriva: sesgo mediano del retador {d['sesgo_mediano_retador']}, del campeón "
                     f"{d['sesgo_mediano_campeon']}; PSI {d['psi']}.\n")
    if entry.get('candidato'):
        lines.append(f"\nCandidato `{entry['candidato']}` en `data/processed/inferencia/candidatos/`. Para publicarlo: "
                     f"`python -m precio_entorno.apify_analytics empaquetar --candidato {entry['candidato']}`.\n")
    return ''.join(lines)


def record(entry, registry=None, state=None):
    registry, state = registry or REGISTRY, state or STATE
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
    state.write_text(json.dumps(entry, ensure_ascii=False, indent=1, default=str) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--base', type=Path, default=ds.DEFAULT_DB)
    parser.add_argument('--capturas', type=Path, default=ds.DEFAULT_RAW)
    parser.add_argument('--poi', type=Path, nargs='+', default=list(ds.DEFAULT_POI))
    parser.add_argument('--ventana-dias', type=int, default=ds.VENTANA_DIAS)
    parser.add_argument('--minimo-nuevos', type=int, default=MIN_NEW)
    parser.add_argument('--dias-prueba', type=int, default=TEST_DAYS)
    parser.add_argument('--remuestreos', type=int, default=1000)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    frame, summary = ds.build(ds.read_store(args.base), ds.capture_origins(args.capturas), load_osm(*args.poi),
                              args.ventana_dias)
    df = prepare(frame)
    previous = last_cycle_end(read_registry())
    fresh = int((df['captured_at'] > previous).sum()) if previous is not None else int(len(df))
    entry = {'fecha_utc': now.isoformat(timespec='seconds'), 'datos': summary,
             'datos_hasta': str(df['captured_at'].max()), 'nuevos_desde_ultimo_ciclo': fresh}
    if fresh < args.minimo_nuevos:
        entry['estado'] = 'sin_cambios'
        record(entry)
        print(f'Ciclo: {fresh} avisos nuevos (< {args.minimo_nuevos}); no se entrena.')
        return
    work = WORK / now.strftime('%Y%m%d-%H%M')
    work.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path_or_buf=work / 'dataset_modelo.csv', index=False)
    try:
        champion = load_champion()
        entry['campeon'] = champion.get('version') if champion else None
        entry['comparacion'] = compare(df, args.dias_prueba, champion, args.remuestreos)
        entry['estado'] = 'candidato' if entry['comparacion']['compuerta']['aprobado'] else 'rechazado'
        if entry['estado'] == 'candidato':
            version, mae = build_candidate(df, pd.Timestamp(entry['comparacion']['corte']), args.remuestreos,
                                           args.poi, work)
            entry.update(candidato=version, mae_cv_candidato=mae)
    except ValueError as error:
        entry.update(estado='error', error=str(error)[:300])
    (work / 'informe.md').write_text(markdown(entry), encoding='utf-8')
    record(entry)
    print(f"Ciclo: {entry['estado']} · informe en {work / 'informe.md'}")


if __name__ == '__main__':
    main()
