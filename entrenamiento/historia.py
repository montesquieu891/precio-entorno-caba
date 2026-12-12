"""Historia de cada aviso: cuándo apareció, cómo cambió su precio y si dejó de publicarse.

    python -m entrenamiento.historia                         # venta → data/processed/dataset-base/historia.csv
    python -m entrenamiento.historia --base data/local/real-alquiler.sqlite3 --salida data/processed/alquiler
    python -m entrenamiento.historia --marcados data/processed/inferencia/marcados.csv   # chequeo de la alerta

Sirve para tres cosas:
- **Deriva:** cuánto y en qué sentido se mueven los precios de los avisos que siguen publicados.
- **Chequeo externo de la alerta:** ¿los avisos marcados como «debajo de la referencia» dejan de publicarse
  antes que el resto? (`kaplan_meier`, `logrank`). Es un indicio, no una prueba: dejar de publicarse no
  siempre es vender.
- **Tiempo en el mercado**, cuando haya meses de datos.

Límite importante: un aviso pasa a `no_visto` solo cuando falta en un **barrido completo** de su fuente, y a
`baja` cuando falta en dos seguidos (`precio_entorno.store`). Las corridas incrementales no lo detectan. Por eso
la baja solo se observa en las fuentes con barridos completos, y su fecha es la del barrido (resolución de
días o semanas). Lo que no se dio de baja queda **censurado** en su última vista.
"""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / 'data/local/real.sqlite3'
DEFAULT_OUT = ROOT / 'data/processed/dataset-base'
BAJA = ('no_visto', 'baja')


def read_events(path):
    """Precios vistos y estado actual de cada aviso, leídos en modo solo lectura."""
    with closing(sqlite3.connect(f'file:{Path(path).as_posix()}?mode=ro', uri=True)) as db:
        prices = pd.read_sql_query('SELECT listing_id AS id, price, currency, seen_at FROM listing_prices '
                                   'ORDER BY listing_id, seen_at, rowid', db)
        listings = pd.read_sql_query('SELECT id, status, status_at, last_seen FROM listings', db)
    return prices, listings


def to_time(series):
    return pd.to_datetime(series, format='ISO8601', utc=True, errors='coerce').dt.tz_convert(None)


def build(prices, listings):
    """Una fila por aviso con su historia de precio y su vigencia."""
    prices = prices.assign(seen_at=to_time(prices['seen_at'])).sort_values(['id', 'seen_at'], kind='stable')
    by_id = prices.groupby('id')
    history = pd.DataFrame({
        'primera_vista': by_id['seen_at'].min(),
        'precio_inicial': by_id['price'].first(),
        'precio_final': by_id['price'].last(),
        'cambios_de_precio': by_id['price'].count() - 1,
        'ultimo_precio_visto': by_id['seen_at'].max(),
    })
    changed = prices[by_id['price'].diff().fillna(0).ne(0)]
    history['primer_cambio'] = changed.groupby('id')['seen_at'].min()
    history['cambio_pct'] = (history['precio_final'] / history['precio_inicial'] - 1).mul(100).round(2)
    state = listings.set_index('id')
    history = history.join(state[['status', 'status_at', 'last_seen']], how='left')
    history['last_seen'] = to_time(history['last_seen'])
    history['status_at'] = to_time(history['status_at'])
    history['ultima_vista'] = history[['last_seen', 'ultimo_precio_visto']].max(axis=1)
    history['dado_de_baja'] = history['status'].isin(BAJA)
    end = history['status_at'].where(history['dado_de_baja'], history['ultima_vista'])
    history['dias_publicado'] = (end - history['primera_vista']).dt.total_seconds().div(86_400).clip(lower=0)
    history['dias_hasta_primer_cambio'] = (history['primer_cambio'] - history['primera_vista']).dt.days
    history['fuente'] = history.index.to_series().str.split(':', n=1).str[0]
    return history.drop(columns=['last_seen', 'ultimo_precio_visto']).reset_index()


def kaplan_meier(durations, events):
    """Supervivencia de Kaplan–Meier: tiempo, en riesgo, eventos y S(t) en cada tiempo con eventos."""
    d = np.asarray(durations, dtype=float)
    e = np.asarray(events, dtype=bool)
    times, deaths = np.unique(d[e], return_counts=True)
    at_risk = len(d) - np.searchsorted(np.sort(d), times, side='left')
    survival = np.cumprod(1 - deaths / at_risk)
    return pd.DataFrame({'t': times, 'en_riesgo': at_risk, 'eventos': deaths, 'supervivencia': survival})


def logrank(durations, events, group):
    """Prueba log-rank de dos grupos (group True/False): estadístico χ² con 1 gl y su p-valor."""
    d = np.asarray(durations, dtype=float)
    e = np.asarray(events, dtype=bool)
    g = np.asarray(group, dtype=bool)
    times = np.unique(d[e])
    if not len(times) or g.all() or not g.any():
        return {'chi2': np.nan, 'p_valor': np.nan, 'observados': 0, 'esperados': np.nan}
    n = len(d) - np.searchsorted(np.sort(d), times, side='left')
    n1 = g.sum() - np.searchsorted(np.sort(d[g]), times, side='left')
    deaths = np.searchsorted(np.sort(d[e]), times, side='right') - np.searchsorted(np.sort(d[e]), times, side='left')
    d1 = (np.searchsorted(np.sort(d[e & g]), times, side='right')
          - np.searchsorted(np.sort(d[e & g]), times, side='left'))
    expected = deaths * n1 / n
    variance = deaths * (n1 / n) * (1 - n1 / n) * (n - deaths) / np.maximum(n - 1, 1)
    chi2 = (d1.sum() - expected.sum()) ** 2 / variance.sum() if variance.sum() > 0 else np.nan
    return {'chi2': float(chi2), 'p_valor': float(stats.chi2.sf(chi2, 1)) if np.isfinite(chi2) else np.nan,
            'observados': int(d1.sum()), 'esperados': float(expected.sum())}


def summary(history):
    """Conteos para el manifiesto: cambios de precio, bajas observadas y fuentes donde se pueden observar."""
    bajas = history.groupby('fuente')['dado_de_baja'].sum()
    changed = history[history['cambios_de_precio'].gt(0)]
    return {
        'avisos': len(history),
        'con_cambios_de_precio': len(changed),
        'cambio_pct_mediano': float(changed['cambio_pct'].median()) if len(changed) else None,
        'bajas_por_fuente': bajas.astype(int).to_dict(),
        'fuentes_con_bajas_observables': sorted(bajas[bajas > 0].index),
        'dias_publicado_mediano': float(history['dias_publicado'].median()),
    }


def alert_check(history, flagged_ids):
    """¿Los avisos marcados dejan de publicarse antes? Solo con las fuentes donde la baja es observable.

    Devuelve la mediana de días hasta la baja (Kaplan–Meier) de cada grupo y la prueba log-rank.
    """
    observable = history[history['fuente'].isin(summary(history)['fuentes_con_bajas_observables'])]
    flagged = observable['id'].isin(set(flagged_ids))
    out = {'avisos': len(observable), 'marcados': int(flagged.sum()),
           'logrank': logrank(observable['dias_publicado'], observable['dado_de_baja'], flagged)}
    for label, rows in (('marcados', observable[flagged]), ('resto', observable[~flagged])):
        curve = kaplan_meier(rows['dias_publicado'], rows['dado_de_baja'])
        below = curve[curve['supervivencia'] <= 0.5]
        out[f'mediana_dias_{label}'] = float(below['t'].iloc[0]) if len(below) else None
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--base', type=Path, default=DEFAULT_DB)
    parser.add_argument('--salida', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--marcados', type=Path, help='CSV con una columna `id` de avisos marcados por la alerta')
    args = parser.parse_args(argv)
    if not args.base.exists():
        parser.exit(1, f'Error: no existe la base {args.base}\n')
    history = build(*read_events(args.base))
    args.salida.mkdir(parents=True, exist_ok=True)
    history.to_csv(args.salida / 'historia.csv', index=False)
    result = summary(history)
    if args.marcados:
        result['chequeo_alerta'] = alert_check(history, pd.read_csv(args.marcados)['id'])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
