"""Entrena y guarda el modelo de precios publicados (venta en USD o alquiler en ARS) con el protocolo único.

Nunca entra en el Actor de Apify. El artefacto queda en `data/processed/inferencia/` y se publica en la
carpeta del Actor con `python -m precio_entorno.apify_analytics empaquetar`. La carga y la predicción
viven en `actores/analytics/src/inferencia.py`.

    python -m entrenamiento.dataset            # 1. dataset desde la base
    python -m entrenamiento.evaluar            # 2. protocolo único: MAE y predicciones fuera de pliegue
    python -m entrenamiento.entrenar entrenar  # 3. reajuste con todos los datos y artefacto
    python -m entrenamiento.entrenar predecir  # con el modelo publicado en el Actor

    python -m entrenamiento.entrenar entrenar --dataset data/processed/dataset-alquiler/dataset_modelo.csv \
        --evaluacion reports/modelo-alquiler/evaluacion.json \
        --oof data/processed/evaluacion-alquiler/predicciones_oof.csv --salida data/processed/inferencia-alquiler

El modelo de alquiler no va al Actor: lo usa `precio_entorno.valuaciones --operacion alquiler` para la web.

El MAE que acompaña al artefacto es el de la CV anidada de `entrenamiento.evaluar`. Ese número mide el
procedimiento (elegir familia e hiperparámetros con validación agrupada y reajustar con todo), que es
exactamente lo que se guarda acá. El artefacto lleva también:
- `referencias_poi`: los puntos de interés, para que el Actor calcule las variables de entorno sin leer archivos;
- `calibracion`: los residuos logarítmicos para el p-valor conformal de la alerta (`negocio.py`), con la
  calibración que eligió la prueba hacia adelante: `cv` (fuera de pliegue, globales y por fuente) o `reciente`
  (avisos nuevos de la validación temporal interna, globales);
- `ids_entrenamiento`: los avisos usados en el ajuste, para no presentarlos como avisos nuevos;
- `referencias_vecinos`: pines precisos y log(USD/m²) del entrenamiento, para las variables de vecinos;
- `medianas_superficie`: la superficie mediana por barrio y ambientes, para la regla de errores de carga del servicio;
- `unidad_estandar` e `indice_incertidumbre`: la unidad del índice por barrio y el desvío del índice entre
  reajustes del modelo (`entrenamiento.indice_barrios`);
- `intervalo`: los modelos P10 y P90 y su ajuste conformal por tipo de unidad (`entrenamiento.intervalos`),
  con la calibración que eligió la prueba hacia adelante.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from threadpoolctl import threadpool_limits

from actores.analytics.src.entrada import area_medians, validate
from actores.analytics.src.inferencia import load, predict
from entrenamiento import indice_barrios, intervalos
from entrenamiento.comparar_modelos import load_dataset
from entrenamiento.dataset import DEFAULT_POI, OPERACIONES, poi_references
from entrenamiento.evaluar import (DEFAULT_DATASET, DEFAULT_OUT as DEFAULT_EVAL, DEFAULT_REPORT,
                                   MIN_CALIBRATION_BY_SOURCE, model_features, oof_calibration, quantile_params,
                                   recent_calibration, select, training_refs, with_neighbor_split)
from entrenamiento.modelo import load_osm
from precio_entorno.valuaciones import standard_unit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / 'data/processed/inferencia'
PROCEDURE = 'Procedimiento publicado'


def calibration(oof, min_n=MIN_CALIBRATION_BY_SOURCE):
    """Calibración `cv` de la alerta: residuos log fuera de pliegue (globales y por fuente), ordenados."""
    return oof_calibration(oof, min_n=min_n)


def alert_calibration_for(method, oof, model, df, numeric, categorical):
    """La calibración de la alerta que eligió la prueba hacia adelante, y su nombre.

    `reciente` usa los residuos en los avisos nuevos de la validación temporal interna sobre todos los datos;
    si no hay avisos nuevos suficientes, vuelve a `cv`."""
    if method == 'reciente':
        recent = recent_calibration(model, df, numeric, categorical)
        if recent is not None:
            return recent, 'reciente'
    return calibration(oof), 'cv'


def trusted_segments(ranges):
    """Tipos de unidad cuyo rango cubrió bien las dos colas en la prueba hacia adelante.

    El servicio muestra el rango solo para esos tipos: un rango que en avisos nuevos deja afuera a uno de cada
    tres por arriba no se presenta como si fuera del 80 %.
    """
    by_type = (ranges.get('cobertura') or {}).get('por_tipo', {})
    return sorted(kind for kind, c in by_type.items() if intervalos.within_tolerance(c))


def headline(evaluation):
    """Lo que el artefacto informa de su error, tomado del protocolo único."""
    models = evaluation['cv_anidada']['modelos']
    proc = models[PROCEDURE]['todos']
    fwd = evaluation.get('hacia_adelante', {})
    return {
        'protocolo': 'CV anidada agrupada 5×3 (entrenamiento.evaluar)',
        'mae_procedimiento_cv': proc['mae'], 'mae_procedimiento_cv_ic95': proc['mae_ic95'],
        'mdape_pct_cv': proc['mdape_pct'], 'dentro_20_pct_cv': proc['dentro_20_pct'],
        'mae_referencia_cv': models['Mediana de comparables']['todos']['mae'],
        'mae_campos_basicos_cv': models['Procedimiento · solo campos básicos']['todos']['mae'],
        'mae_basicos_y_entorno_cv': models['Procedimiento · básicos + entorno']['todos']['mae'],
        'hacia_adelante': {k: fwd.get(k) for k in ('corte', 'procedimiento', 'referencia', 'vs_referencia')},
        'evaluacion_generada_utc': evaluation.get('generado_utc'),
    }


def train(df, oof, evaluation, refs, families=None):
    """Reajusta el procedimiento con todos los avisos aptos y arma el bundle publicado."""
    operation = 'alquiler' if 'moneda' in df else 'venta'
    if 'captured_at' in df:
        # Las calibraciones `reciente` cortan por fecha: del CSV llega como texto.
        df = df.assign(captured_at=pd.to_datetime(df['captured_at']))
    validate(df, target=True, operation=operation)
    numeric, categorical = model_features(df)
    ranges = evaluation.get('hacia_adelante', {}).get('rangos') or {}
    method = ranges.get('metodo_elegido', 'cv')
    alert_method = (evaluation.get('hacia_adelante', {}).get('calibracion_alerta') or {}).get('metodo_elegido', 'cv')
    with threadpool_limits(limits=1):
        chosen, model, searches = select(with_neighbor_split(df), numeric, categorical, families)
        interval = intervalos.train_intervals(df, numeric, categorical, quantile_params(searches), method,
                                              with_neighbor_split)
        alert, alert_method = alert_calibration_for(alert_method, oof, model, df, numeric, categorical)
    interval['tipos_confiables'] = trusted_segments(ranges)
    fit_rows = df[df['entrena']] if 'entrena' in df else df
    unit = standard_unit(df)
    if 'moneda' in categorical:
        unit['moneda'] = 'ARS'  # el índice de alquiler compara la misma unidad publicada en pesos
    with threadpool_limits(limits=1):
        index_sd = indice_barrios.model_uncertainty(clone(model), with_neighbor_split(df), numeric, categorical, unit)
    report = {
        'fecha_utc': datetime.now(timezone.utc).isoformat(), 'sklearn': sklearn.__version__,
        'operacion': operation, 'moneda_objetivo': OPERACIONES[operation]['moneda'],
        'familia': chosen, 'parametros': searches[chosen].best_params_,
        'mae_interno_por_familia': {n: round(-s.best_score_, 1) for n, s in searches.items()},
        'avisos_ajuste': int(len(fit_rows)), 'avisos_excluidos_por_error_de_carga': int(len(df) - len(fit_rows)),
        'variables_numericas': numeric, 'variables_categoricas': categorical,
        'variables_de_entorno_en_el_artefacto': sorted(refs),
        'indice_barrios': {'unidad_estandar': unit, 'reajustes_para_el_desvio_del_modelo': index_sd['reajustes']},
        'rango': {'alfa_por_cola': interval['alfa_por_cola'], 'calibracion': interval['metodo'],
                  'ajuste_log': interval['ajuste'], 'tipos_confiables': interval['tipos_confiables']},
        'alerta': {'calibracion': alert_method, 'residuos': int(len(alert['global'])),
                   'fuentes_con_calibracion_propia': sorted(alert['por_fuente'])},
        **headline(evaluation),
        'nota': 'Precio de publicación (primera vista), no tasación ni precio de cierre. El MAE es el del '
                'procedimiento en CV anidada agrupada; la prueba hacia adelante es la confirmación temporal.',
    }
    bundle = {'model': model, 'numeric': numeric, 'categorical': categorical,
              'barrios': sorted(df['neighborhood'].unique()), 'referencias_poi': refs,
              'referencias_vecinos': training_refs(df), 'intervalo': interval,
              'calibracion': alert, 'ids_entrenamiento': sorted(fit_rows['id']),
              'medianas_superficie': area_medians(df), 'unidad_estandar': unit, 'indice_incertidumbre': index_sd,
              'operacion': operation, 'moneda_objetivo': OPERACIONES[operation]['moneda'],
              'precio_minimo': OPERACIONES[operation]['precio_minimo'], 'report': report}
    return bundle, report


def save(bundle, report, out):
    out.mkdir(parents=True, exist_ok=True)
    version = hashlib.sha256(json.dumps(report, sort_keys=True, default=str).encode()).hexdigest()[:16]
    bundle['version'] = report['version'] = version
    # Comprimido: la API de Apify acepta hasta 9 MiB de código por versión, y el modelo viaja ahí en base64.
    joblib.dump(bundle, out / 'modelo.joblib', compress=3)
    report['artefacto_sha256'] = hashlib.sha256((out / 'modelo.joblib').read_bytes()).hexdigest()
    (out / 'evaluacion.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str),
                                         encoding='utf-8')
    return version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('operacion', choices=['entrenar', 'predecir'])
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--evaluacion', type=Path, default=DEFAULT_REPORT / 'evaluacion.json')
    parser.add_argument('--oof', type=Path, default=DEFAULT_EVAL / 'predicciones_oof.csv')
    parser.add_argument('--poi', type=Path, nargs='+', default=list(DEFAULT_POI))
    parser.add_argument('--salida', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    try:
        df = load_dataset(args.dataset)
        if 'entrena' in df:
            df['entrena'] = df['entrena'].astype(bool)
        if args.operacion == 'entrenar':
            evaluation = json.loads(args.evaluacion.read_text(encoding='utf-8'))
            oof = pd.read_csv(args.oof)
            bundle, report = train(df, oof, evaluation, poi_references(load_osm(*args.poi)))
            report['dataset_sha256'] = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
            version = save(bundle, report, args.salida)
            print(f"Modelo {version} ({report['operacion']}): {report['familia']} · MAE CV "
                  f"{report['mae_procedimiento_cv']} {report['moneda_objetivo']}/m2")
        else:
            bundle = load()
        args.salida.mkdir(parents=True, exist_ok=True)
        predict(bundle, df).to_csv(path_or_buf=args.salida / 'predicciones.csv', index=False)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    main()
