"""Sonda de Vercel: mide el arranque en frío y la respuesta en caliente contra los límites de docs/PERFORMANCE.md.

    python -m precio_entorno.sonda

Los límites viven acá y PERFORMANCE.md los cita. El primer pedido cuenta como arranque en frío: la sonda corre cada
seis horas y Vercel recicla la instancia antes, salvo que alguien haya entrado justo. Después mide cada ruta varias
veces y se queda con la mediana. Termina con código 1 si algún valor pasa su límite, así GitHub avisa por correo
(`.github/workflows/sonda.yml`). Solo hace GET a rutas públicas del modo demostración: no manda ni lee datos reales.
"""

import statistics
import sys
import time
from urllib.request import urlopen

URL = 'https://precio-entorno-caba.vercel.app'
ROUTES = ('/api/estado', '/api/barrios', '/api/barrios/Caballito/avisos')
COLD_BUDGET_S = 5.0
WARM_BUDGET_S = 0.5
SAMPLES = 5
TIMEOUT_S = 30


def fetch(url):
    with urlopen(url, timeout=TIMEOUT_S) as response:
        response.read()


def elapsed(get, url, clock=time.perf_counter):
    start = clock()
    get(url)
    return clock() - start


def median_elapsed(get, url, clock):
    return statistics.median(elapsed(get, url, clock) for _ in range(SAMPLES))


def measure(get=fetch, base=URL, clock=time.perf_counter):
    """Segundos del primer pedido y mediana en caliente por ruta. Un error de red sale como excepción."""
    cold = elapsed(get, base + ROUTES[0], clock)
    return cold, {path: median_elapsed(get, base + path, clock) for path in ROUTES}


def problems(cold, warm):
    found = [f'Arranque en frío: {cold:.2f} s (límite {COLD_BUDGET_S:g} s).'] if cold > COLD_BUDGET_S else []
    return found + [f'{path} en caliente: {s:.2f} s (límite {WARM_BUDGET_S:g} s).'
                    for path, s in warm.items() if s > WARM_BUDGET_S]


def main():
    cold, warm = measure()
    print(f'Arranque en frío: {cold:.2f} s')
    for path, seconds in warm.items():
        print(f'{path}: {seconds:.3f} s (mediana de {SAMPLES})')
    found = problems(cold, warm)
    for problem in found:
        print(f'- {problem}')
    sys.exit(1 if found else 0)


if __name__ == '__main__':
    main()
