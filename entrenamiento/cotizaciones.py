"""Tipo de cambio oficial del BCRA para llevar los alquileres publicados en USD a pesos.

    python -m entrenamiento.cotizaciones --desde 2026-11-01            # baja la serie una vez
    python -m entrenamiento.cotizaciones --desde 2026-11-01 --hasta 2026-12-31
    python -m entrenamiento.cotizaciones                               # la extiende hasta hoy (tarea programada)

Fuente: API pública de Estadísticas Cambiarias del BCRA (`/estadisticascambiarias/v1.0/Cotizaciones/USD`),
sin clave y sin robots.txt que la restrinja. Se guarda en `data/raw/bcra-cotizaciones/usd-oficial.json`
con la fecha de descarga y la URL, y el modelo lee ese archivo: no consulta la API al entrenar ni al valuar.

Por qué el oficial y no el MEP: el BCRA no publica el MEP. Dentro de una ventana corta, la brecha entre los
dos casi no cambia, así que usar uno u otro multiplica todos los avisos en USD por la misma constante, y el
modelo la absorbe con la variable `moneda`. Cuando la base cubra meses, conviene volver a medirlo.

La conversión es una vista derivada: el precio publicado y su moneda se conservan en el dataset.
Cada aviso usa la cotización del día de su primera vista; un día sin cotización (fin de semana o feriado)
usa la del último día hábil anterior, hasta `MAX_GAP_DAYS` días. Más allá (la serie dejó de actualizarse) el aviso
queda sin cotización: el dataset lo cuenta en `sin_cotizacion` y no lo convierte con un valor viejo.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = 'https://api.bcra.gob.ar/estadisticascambiarias/v1.0/Cotizaciones/USD'
DEFAULT_PATH = ROOT / 'data/raw/bcra-cotizaciones/usd-oficial.json'
USER_AGENT = 'luga-datos/1.0 (investigacion academica)'
MAX_GAP_DAYS = 5  # cubre un fin de semana largo con feriados; más que eso es una serie sin actualizar


def fetch(start, end):
    """{fecha: ARS por USD} de la API del BCRA entre `start` y `end` (AAAA-MM-DD)."""
    import httpx  # diferido: solo hace falta para bajar la serie

    response = httpx.get(API, params={'fechadesde': start, 'fechahasta': end},
                         headers={'User-Agent': USER_AGENT}, timeout=60)
    response.raise_for_status()
    return {row['fecha']: rate_of(row) for row in response.json()['results']}


def rate_of(row):
    usd = [d['tipoCotizacion'] for d in row['detalle'] if d['codigoMoneda'] == 'USD']
    if not usd:
        raise ValueError(f'El BCRA no informó USD el {row["fecha"]}.')
    return float(usd[0])


def save(rates, path=DEFAULT_PATH, start=None, end=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {'fuente': 'BCRA · Estadísticas Cambiarias v1.0 (tipo de cambio oficial, ARS por USD)',
               'url': API, 'desde': start, 'hasta': end,
               'descargado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
               'cotizaciones': dict(sorted(rates.items()))}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return path


def load(path=DEFAULT_PATH):
    """La serie guardada como `pd.Series` (índice de fechas, ARS por USD), más sus metadatos."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    series = pd.Series(data['cotizaciones'], dtype=float)
    series.index = pd.to_datetime(series.index)
    return series.sort_index(), {k: v for k, v in data.items() if k != 'cotizaciones'}


def rate_on(dates, series, max_gap_days=MAX_GAP_DAYS):
    """Cotización de cada fecha: la del mismo día o la del último día hábil anterior, a lo sumo `max_gap_days`
    días antes.

    Una fecha anterior al primer dato de la serie, o a más de `max_gap_days` del último dato previo, queda sin
    cotización (NaN): no se inventa hacia atrás ni se arrastra un valor viejo.
    Acepta fechas ISO con o sin hora y con o sin zona (las sin zona se toman como UTC, igual que la base).
    """
    days = pd.to_datetime(pd.Series(dates), format='ISO8601', utc=True).dt.tz_convert(None).dt.normalize()
    index = series.index.union(days.dropna().unique())
    found = series.reindex(index).ffill()
    last_quote = pd.Series(series.index, index=series.index).reindex(index).ffill()
    found[(found.index - last_quote).dt.days > max_gap_days] = float('nan')
    return days.map(found).astype(float).to_numpy()


def today_in_buenos_aires():
    """La fecha de hoy en Buenos Aires: el BCRA rechaza (HTTP 400) un rango que termina en un día que allá no llegó."""
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()


def latest(series, today=None, max_gap_days=MAX_GAP_DAYS):
    """(fecha, ARS por USD) de la última cotización; ValueError si la serie quedó vieja respecto de `today`."""
    today = pd.Timestamp(today or today_in_buenos_aires())
    last = series.index[-1]
    if (today - last).days > max_gap_days:
        raise ValueError(f'La serie del BCRA termina el {last:%d/%m/%Y}: actualizala con '
                         '`python -m entrenamiento.cotizaciones`.')
    return last, float(series.iloc[-1])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--desde', help='por defecto, el inicio de la serie guardada (se baja de nuevo entera)')
    parser.add_argument('--hasta', default=today_in_buenos_aires().isoformat())
    parser.add_argument('--salida', type=Path, default=DEFAULT_PATH)
    args = parser.parse_args(argv)
    start = args.desde
    if start is None:
        if not args.salida.exists():
            parser.exit(1, 'Error: no hay serie guardada; la primera vez pasá --desde AAAA-MM-DD.\n')
        start = load(args.salida)[1]['desde']
    rates = fetch(start, args.hasta)
    path = save(rates, args.salida, start, args.hasta)
    values = list(rates.values())
    print(f'{len(rates)} días hábiles · ARS {min(values):,.0f} a {max(values):,.0f} por USD · {path}')


if __name__ == '__main__':
    main()
