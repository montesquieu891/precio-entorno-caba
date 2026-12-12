"""Tipo de cambio oficial del BCRA para llevar los alquileres publicados en USD a pesos.

    python -m entrenamiento.cotizaciones --desde 2026-11-01            # baja la serie una vez
    python -m entrenamiento.cotizaciones --desde 2026-11-01 --hasta 2026-12-31

Fuente: API pública de Estadísticas Cambiarias del BCRA (`/estadisticascambiarias/v1.0/Cotizaciones/USD`),
sin clave y sin robots.txt que la restrinja. Se guarda en `data/raw/bcra-cotizaciones/usd-oficial.json`
con la fecha de descarga y la URL, y el modelo lee ese archivo: no consulta la API al entrenar ni al valuar.

Por qué el oficial y no el MEP: el BCRA no publica el MEP. Dentro de una ventana corta, la brecha entre los
dos casi no cambia, así que usar uno u otro multiplica todos los avisos en USD por la misma constante, y el
modelo la absorbe con la variable `moneda`. Cuando la base cubra meses, conviene volver a medirlo.

La conversión es una vista derivada: el precio publicado y su moneda se conservan en el dataset.
Cada aviso usa la cotización del día de su primera vista; un día sin cotización (fin de semana o feriado)
usa la del último día hábil anterior.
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


def rate_on(dates, series):
    """Cotización de cada fecha: la del mismo día o la del último día hábil anterior.

    Una fecha anterior al primer dato de la serie queda sin cotización (NaN): no se inventa hacia atrás.
    Acepta fechas ISO con o sin hora y con o sin zona (las sin zona se toman como UTC, igual que la base).
    """
    days = pd.to_datetime(pd.Series(dates), format='ISO8601', utc=True).dt.tz_convert(None).dt.normalize()
    found = series.reindex(series.index.union(days.dropna().unique())).ffill()
    return days.map(found).astype(float).to_numpy()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--desde', required=True)
    parser.add_argument('--hasta', default=datetime.now(timezone.utc).date().isoformat())
    parser.add_argument('--salida', type=Path, default=DEFAULT_PATH)
    args = parser.parse_args(argv)
    rates = fetch(args.desde, args.hasta)
    path = save(rates, args.salida, args.desde, args.hasta)
    values = list(rates.values())
    print(f'{len(rates)} días hábiles · ARS {min(values):,.0f} a {max(values):,.0f} por USD · {path}')


if __name__ == '__main__':
    main()
