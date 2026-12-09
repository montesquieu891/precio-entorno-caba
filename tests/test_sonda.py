"""Sonda de Vercel, sin red: un reloj y un GET de mentira."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from precio_entorno import sonda


class FakeClock:
    """Cada pedido avanza el reloj lo que diga `durations` para su URL; el primero, `first`."""

    def __init__(self, durations, first):
        self.now, self.durations, self.first, self.calls = 0.0, durations, first, []

    def get(self, url):
        self.calls.append(url)
        self.now += self.first if len(self.calls) == 1 else self.durations[url.removeprefix(sonda.URL)]

    def __call__(self):
        return self.now


class SondaTests(unittest.TestCase):
    def test_measures_cold_start_then_the_median_of_each_route(self):
        clock = FakeClock({'/api/estado': 0.3, '/api/barrios': 0.35, '/api/barrios/Caballito/avisos': 0.6}, first=4.1)
        cold, warm = sonda.measure(clock.get, clock=clock)
        self.assertAlmostEqual(cold, 4.1)
        self.assertEqual(len(clock.calls), 1 + sonda.SAMPLES * len(sonda.ROUTES))
        self.assertEqual(sonda.problems(cold, warm), ['/api/barrios/Caballito/avisos en caliente: 0.60 s (límite 0.5 s).'])

    def test_cold_start_over_budget_is_a_problem(self):
        self.assertEqual(sonda.problems(5.2, {'/api/estado': 0.3}), ['Arranque en frío: 5.20 s (límite 5 s).'])
        self.assertEqual(sonda.problems(4.9, {'/api/estado': 0.5}), [])

    def test_main_fails_the_workflow_when_a_budget_is_broken(self):
        with patch.object(sonda, 'measure', return_value=(6.0, {'/api/estado': 0.3})), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stop:
                sonda.main()
        self.assertEqual(stop.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
