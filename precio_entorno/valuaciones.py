"""Valuaciones del modelo para la web: la referencia de cada aviso vigente y el índice por barrio.

    python -m precio_entorno.valuaciones                               # con el modelo publicado en el Actor
    python -m precio_entorno.valuaciones --modelo data/processed/inferencia   # con un candidato sin publicar

Hay un solo servicio de valuación: `inferencia.predict` (la referencia y su rango) y `negocio.compare_with_reference`
(la lectura frente al precio publicado, con el p-valor conformal y Benjamini–Hochberg), los mismos que usa el Actor.
Este módulo los corre una vez por captura (`actualizar --inferencia`) y deja el resultado en
`data/processed/valuaciones/venta.json`. La web lee ese archivo: no carga el modelo ni necesita scikit-learn, así que
lo que ve una persona es lo mismo que sale en Sheets y en Looker.

**Índice por barrio.** La mediana de los avisos de un barrio mezcla tamaños y antigüedades: un barrio con muchos
monoambientes nuevos parece caro por m² aunque la ubicación no lo sea. El índice responde otra pregunta: cuánto
espera el modelo, en USD/m², por **la misma unidad estándar** (2 ambientes, 50 m², la antigüedad mediana de CABA,
unidad suelta, sin rasgos declarados) puesta en la ubicación de cada aviso vigente del barrio.
- Se promedia en log sobre los avisos del barrio. La varianza suma dos partes: qué ubicaciones tiene el barrio
  (bootstrap por edificio, pines exactos a ~10 m) y el modelo mismo (desvío entre reajustes que trae el artefacto,
  `entrenamiento.indice_barrios`). Un artefacto sin ese desvío no publica índice: el IC saldría angosto de mentira.
- Los barrios con pocos avisos se contraen hacia la media de CABA con Bayes empírico: el peso del barrio es
  τ² / (τ² + v), con v la varianza bootstrap de su promedio y τ² la varianza entre barrios (método de momentos).
- Es un precio de publicación esperado, no una tasación ni un precio de cierre. Describe a los avisos vigentes:
  un barrio con pocos avisos o concentrados en una zona queda descrito por esa zona.

Solo venta en USD: el modelo de alquiler todavía no existe.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/processed/valuaciones/venta.json'
UNIT = {'covered_area': 50.0, 'rooms': 2, 'garages': 0.0, 'unidades_mismo_edificio': 1.0}
UNIT_TEXT = '2 ambientes, 50 m² cubiertos, antigüedad mediana, unidad suelta, sin rasgos declarados'
DRAWS = 500
EXACT_PIN_DECIMALS = 4  # ~10 m: avisos con el mismo pin exacto redondeado son el mismo edificio
NOTE = ('Precio de publicación esperado por el modelo, no tasación ni precio de cierre. El rango P10–P90 se muestra '
        'solo para los tipos de unidad en los que cubrió bien en avisos nuevos.')


def frame_from(store):
    """Avisos vigentes en USD de la base, con los nombres que espera el modelo."""
    import pandas as pd

    frame = pd.DataFrame(store.listings())
    if frame.empty:
        return frame
    frame = frame[frame['currency'].fillna('USD').eq('USD')].copy()
    frame['agency'] = frame['id'].str.split(':').str[0]
    return frame.reset_index(drop=True)


def standard_unit(frame):
    """La unidad estándar del índice: fija la estructura y deja la ubicación de cada aviso."""
    import numpy as np
    import pandas as pd

    from precio_entorno.descripcion import PRICE_FIELDS

    empty = pd.Series(np.nan, index=frame.index)
    ratio = (pd.to_numeric(frame.get('total_area_m2', empty), errors='coerce')
             / pd.to_numeric(frame['covered_area'], errors='coerce')).clip(1, 3).dropna()
    age = pd.to_numeric(frame.get('age_years', empty), errors='coerce')
    age = age[age > 0]
    unit = {**UNIT, 'total_area_m2': round(UNIT['covered_area'] * (float(ratio.median()) if len(ratio) else 1.0), 1),
            'age_years': float(age.median()) if len(age) else float('nan')}
    return {**unit, **dict.fromkeys(PRICE_FIELDS, 0.0)}


def clusters(frame):
    """Edificio de cada aviso para el bootstrap: pin exacto redondeado a ~10 m; si el pin no es exacto, el aviso."""
    from actores.analytics.src.entorno import PIN_EXACTO_M, location

    import numpy as np
    import pandas as pd

    lat, lon, precision = (pd.Series(np.asarray(v, dtype=float), index=frame.index) for v in location(frame))
    key = lat.round(EXACT_PIN_DECIMALS).astype(str) + ',' + lon.round(EXACT_PIN_DECIMALS).astype(str)
    return key.where(precision.le(PIN_EXACTO_M), 'aviso:' + frame['id'].astype(str))


def bootstrap_mean(values, groups, draws, rng):
    """Varianza bootstrap del promedio, remuestreando grupos enteros (bootstrap de Poisson por grupo)."""
    import numpy as np
    import pandas as pd

    sums = pd.Series(values).groupby(np.asarray(groups)).agg(['sum', 'count'])
    weights = rng.poisson(1.0, size=(draws, len(sums)))
    total = weights @ sums['count'].to_numpy()
    means = (weights @ sums['sum'].to_numpy())[total > 0] / total[total > 0]
    return float(np.var(means, ddof=1)) if len(means) > 1 else float('nan')


def shrink(means, variances):
    """Bayes empírico: (media contraída, varianza posterior, peso del barrio) en log, hacia la media de CABA."""
    import numpy as np

    m, v = np.asarray(means, dtype=float), np.asarray(variances, dtype=float)
    v = np.where(np.isfinite(v), v, np.nanmax(v))
    grand = float(np.average(m, weights=1 / v))
    tau2 = max(float(np.var(m, ddof=1) - np.mean(v)), 0.0)
    weight = tau2 / (tau2 + v)
    return grand + weight * (m - grand), weight * v, weight


def barrio_index(bundle, frame, draws=DRAWS, seed=0):
    """Índice hedónico por barrio (ver el docstring del módulo)."""
    import numpy as np
    import pandas as pd

    from actores.analytics.src.inferencia import standard_prediction

    unit = bundle.get('unidad_estandar') or standard_unit(frame)
    log_pred = np.log(standard_prediction(bundle, frame, unit))
    model_sd = (bundle.get('indice_incertidumbre') or {}).get('desvio_log', {})
    groups = clusters(frame)
    rng = np.random.default_rng(seed)
    table = pd.DataFrame({'barrio': frame['neighborhood'], 'log': log_pred, 'grupo': groups})
    rows = [{'barrio': name, 'avisos': len(part), 'media_log': float(part['log'].mean()),
             'var_log': bootstrap_mean(part['log'].to_numpy(), part['grupo'].to_numpy(), draws, rng)
             + model_sd.get(name, np.nan) ** 2}
            for name, part in table.groupby('barrio')]
    out = pd.DataFrame(rows)
    shrunk, post_var, weight = shrink(out['media_log'], out['var_log'])
    half = 1.96 * np.sqrt(post_var)
    barrios = {r.barrio: {'usd_m2': round(float(np.exp(s))), 'ic95': [round(float(np.exp(s - h))), round(float(np.exp(s + h)))],
                          'avisos': int(r.avisos), 'sin_contraer_usd_m2': round(float(np.exp(r.media_log))),
                          'peso_del_barrio': round(float(w), 3)}
               for r, s, h, w in zip(out.itertuples(), shrunk, half, weight)}
    return {'unidad': {**{k: unit[k] for k in ('covered_area', 'rooms', 'total_area_m2', 'age_years')},
                       'texto': UNIT_TEXT},
            'barrios': barrios}


def listing_valuations(bundle, frame):
    """{id: valuación} de cada aviso: la tabla de `negocio.compare_with_reference`, la misma del Actor."""
    import pandas as pd

    from actores.analytics.src.inferencia import predict
    from actores.analytics.src.negocio import compare_with_reference

    predictions = predict(bundle, frame)
    clean = pd.DataFrame({'id': frame['id'], 'ambientes': frame['rooms'], 'superficie_cubierta_m2': frame['covered_area'],
                          'precio': frame['price'], 'precio_m2_usd': frame['price'] / frame['covered_area'],
                          'url': frame.get('url')})
    # Benjamini–Hochberg por barrio: es lo que una persona mira junto, como el Actor mira una tanda por corrida.
    table = pd.concat([compare_with_reference(clean, part, calibration=bundle.get('calibracion'))
                       for _, part in predictions.groupby('neighborhood')], ignore_index=True)
    keep = ['referencia_publicacion_usd', 'referencia_publicacion_usd_m2', 'rango_bajo_usd', 'rango_alto_usd',
            'rango_confiable', 'tipo_unidad', 'diferencia_pct', 'lectura', 'p_valor_conformal', 'en_entrenamiento',
            'probable_error_de_carga', 'barrio_no_visto']
    table = table.set_index('id')[keep]
    for c in ('rango_bajo_usd', 'rango_alto_usd'):
        table[c] = pd.to_numeric(table[c], errors='coerce').round(-3)
    return {i: clean_row(row) for i, row in table.to_dict('index').items()}


def clean_row(row):
    return {k: clean_value(v) for k, v in row.items()}


def clean_value(value):
    """Un valor apto para JSON: NaN → None y tipos de NumPy → nativos."""
    import numpy as np

    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, np.generic):
        value = value.item()
        return None if isinstance(value, float) and np.isnan(value) else value
    return value


def build(store, bundle):
    """Valuaciones de los avisos vigentes en USD y el índice por barrio, con la versión del modelo."""
    frame = frame_from(store)
    if frame.empty:
        raise ValueError('La base no tiene avisos vigentes en USD para valuar.')
    report = bundle.get('report', {})
    return {
        'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'modelo_version': bundle.get('version', 'sin_version'),
        'mae_cv_usd_m2': report.get('mae_procedimiento_cv'),
        'nota': NOTE,
        'avisos': listing_valuations(bundle, frame),
        'indice': barrio_index(bundle, frame) if bundle.get('indice_incertidumbre') else None,
    }


def write(data, path=OUT):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    tmp.replace(path)
    return path


def read(path=OUT):
    """Lo que lee la web: el archivo tal cual, o None si todavía no se generó."""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None


def main(argv=None):
    from actores.analytics.src.inferencia import load
    from precio_entorno.bases import REAL_BASE
    from precio_entorno.store import Store

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--modelo', type=Path, help='carpeta con modelo.joblib y evaluacion.json (por defecto, el del Actor)')
    parser.add_argument('--base', type=Path, default=REAL_BASE)
    parser.add_argument('--salida', type=Path, default=OUT)
    args = parser.parse_args(argv)
    data = build(Store(args.base), load(args.modelo))
    path = write(data, args.salida)
    barrios = (data['indice'] or {}).get('barrios', {})
    print(f"{len(data['avisos'])} avisos valuados y {len(barrios)} barrios en el índice "
          f"(modelo {data['modelo_version']}) · {path}")


if __name__ == '__main__':
    main()
