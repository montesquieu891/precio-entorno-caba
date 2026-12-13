"""Modelo de venta v2: vecinos sin fuga, edificios, rangos CQR, remedios de deriva y familias solo evaluadas
(datos ficticios)."""

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

from actores.analytics.src import entorno, inferencia
from entrenamiento import deriva, entidades, evaluar, intervalos


def frame(rows):
    base = {'neighborhood': 'Caballito', 'covered_area': 50.0, 'rooms': 2, 'entrena': True,
            'captured_at': pd.Timestamp('2026-11-20'), 'agency': 'remax'}
    return pd.DataFrame([{**base, **r} for r in rows])


class NeighborTests(unittest.TestCase):
    def test_cross_fit_never_uses_the_own_group(self):
        df = frame([
            {'id': 'a', 'grupo': 'g1', 'latitude': -34.6100001, 'longitude': -58.4400001, 'precio_m2': 1000.0},
            {'id': 'b', 'grupo': 'g2', 'latitude': -34.6100002, 'longitude': -58.4400002, 'precio_m2': 5000.0},
            {'id': 'c', 'grupo': 'g3', 'latitude': -34.5500001, 'longitude': -58.4000001, 'precio_m2': 3000.0},
        ])
        out = evaluar.with_neighbor_split(df).set_index('id')
        self.assertAlmostEqual(out.loc['a', 'vecinos_precio_m2'], 5000.0)
        self.assertAlmostEqual(out.loc['b', 'vecinos_precio_m2'], 1000.0)
        self.assertTrue(np.isnan(out.loc['c', 'vecinos_precio_m2']))   # nadie a menos de 500 m

    def test_test_rows_use_all_training_and_imprecise_pins_get_nothing(self):
        train = frame([{'id': f't{i}', 'grupo': f'g{i}', 'latitude': -34.6100001 - i * 1e-5,
                        'longitude': -58.4400001, 'precio_m2': 2000.0 + 100 * i} for i in range(4)])
        test = frame([{'id': 'p', 'grupo': 'gp', 'latitude': -34.6100005, 'longitude': -58.4400003,
                       'precio_m2': 1.0},
                      {'id': 'q', 'grupo': 'gq', 'latitude': -34.61, 'longitude': -58.44, 'precio_m2': 1.0}])
        _, probe = evaluar.with_neighbor_split(train, test)
        probe = probe.set_index('id')
        self.assertEqual(probe.loc['p', 'vecinos_n'], 4)
        self.assertAlmostEqual(probe.loc['p', 'vecinos_precio_m2'], np.exp(np.median(np.log([2000, 2100, 2200, 2300]))))
        self.assertTrue(np.isnan(probe.loc['q', 'vecinos_precio_m2']))   # pin a 2 decimales: ~1 km

    def test_service_counts_units_in_the_batch_and_in_training(self):
        refs = entorno.neighbor_refs(frame([{'latitude': -34.6100001, 'longitude': -58.4400001}]), [2500.0])
        batch = frame([{'latitude': -34.6100002, 'longitude': -58.4400002},
                       {'latitude': -34.6100003, 'longitude': -58.4400001},
                       {'latitude': -34.62, 'longitude': -58.45}])
        out = entorno.with_neighbors(batch, refs)
        self.assertEqual(out['unidades_mismo_edificio'].tolist()[:2], [3, 3])
        self.assertTrue(np.isnan(out['unidades_mismo_edificio'].iloc[2]))


class BuildingTests(unittest.TestCase):
    def test_exact_pins_close_together_are_one_building(self):
        df = frame([{'id': 'z:1', 'latitude': -34.6100001, 'longitude': -58.4400001},
                    {'id': 'z:2', 'latitude': -34.6100301, 'longitude': -58.4400001},   # ~3 m
                    {'id': 'z:3', 'latitude': -34.6110001, 'longitude': -58.4400001},   # ~110 m
                    {'id': 'c:4', 'latitude': -34.61, 'longitude': -58.44}])           # redondeado
        buildings = entidades.building_ids(df)
        self.assertEqual(buildings[0], buildings[1])
        self.assertNotEqual(buildings[0], buildings[2])
        self.assertEqual(buildings[3], 'ed:c:4')

    def test_units_are_counted_up_to_their_own_day(self):
        df = frame([{'id': 'z:1', 'latitude': -34.6100001, 'longitude': -58.4400001,
                     'captured_at': pd.Timestamp('2026-11-01'), 'pin_precision_m': 0.1},
                    {'id': 'z:2', 'latitude': -34.6100001, 'longitude': -58.4400001,
                     'captured_at': pd.Timestamp('2026-11-05'), 'pin_precision_m': 0.1},
                    {'id': 'z:3', 'latitude': -34.6100001, 'longitude': -58.4400001,
                     'captured_at': pd.Timestamp('2026-11-05'), 'pin_precision_m': 0.1}])
        units = entidades.units_in_building(df, entidades.building_ids(df))
        self.assertEqual(units.tolist(), [1, 3, 3])

    def test_blocks_join_duplicates_and_buildings(self):
        blocks = entidades.partition_blocks(['u1', 'u1', 'u2', 'u3'], ['e1', 'e2', 'e2', 'e3'])
        self.assertEqual(len(set(blocks[:3])), 1)
        self.assertNotEqual(blocks[0], blocks[3])


class IntervalTests(unittest.TestCase):
    def test_conformal_offsets_cover_each_tail_on_exchangeable_data(self):
        rng = np.random.default_rng(0)
        y_cal, y_new = rng.lognormal(8, 0.3, 4000), rng.lognormal(8, 0.3, 4000)
        low, high = np.full(4000, np.exp(8)), np.full(4000, np.exp(8))   # bordes muy cortos a propósito
        adj = intervalos.offsets(*intervalos.conformity(low, high, y_cal), np.repeat('unidad suelta', 4000))
        lo, hi = intervalos.adjust(low, high, np.repeat('unidad suelta', 4000), adj)
        result = intervalos.coverage(lo, hi, y_new)
        self.assertAlmostEqual(result['debajo'], 0.10, delta=0.02)
        self.assertAlmostEqual(result['encima'], 0.10, delta=0.02)

    def test_choice_prefers_cv_and_otherwise_the_smallest_deviation(self):
        ok = {'debajo': 0.09, 'encima': 0.12}
        bad = {'debajo': 0.05, 'encima': 0.30}
        self.assertEqual(intervalos.choose({'cv': ok, 'reciente': ok}), 'cv')
        self.assertEqual(intervalos.choose({'cv': bad, 'reciente': {'debajo': 0.08, 'encima': 0.2}}), 'reciente')

    def test_service_range_uses_the_adjustment_of_each_unit_type(self):
        class Constant:
            def __init__(self, value):
                self.value = value

            def predict(self, x):
                return np.full(len(x), self.value)

        interval = {'bajo': Constant(2000.0), 'alto': Constant(3000.0),
                    'ajuste': {'global': (0.0, 0.0), 'por_tipo': {'emprendimiento (3+ avisos en el edificio)': (0.0, 0.5)}}}
        df = pd.DataFrame({'covered_area': [50.0, 50.0], 'unidades_mismo_edificio': [5, 1]})
        out = inferencia.price_range(interval, df, df)
        self.assertAlmostEqual(out['rango_alto_usd_m2'].iloc[0], 3000 * np.exp(0.5))
        self.assertAlmostEqual(out['rango_alto_usd_m2'].iloc[1], 3000.0)
        self.assertEqual(out['tipo_unidad'].iloc[1], 'unidad suelta')
        interval['tipos_confiables'] = ['unidad suelta']
        out = inferencia.price_range(interval, df, df)
        self.assertTrue(np.isnan(out['rango_alto_usd_m2'].iloc[0]))
        self.assertEqual(out['rango_confiable'].tolist(), [False, True])


class DriftTests(unittest.TestCase):
    def test_recency_weight_halves_at_the_half_life(self):
        captured = pd.Series(pd.to_datetime(['2026-11-29', '2026-11-15', '2026-11-01']))
        weights = deriva.recency_weights(captured, pd.Timestamp('2026-11-29'), 14)
        np.testing.assert_allclose(weights, [1.0, 0.5, 0.25])
        np.testing.assert_allclose(deriva.recency_weights(captured, pd.Timestamp('2026-11-29'), None), 1.0)

    def test_weights_reach_the_last_step_of_each_family(self):
        families = evaluar.candidates(['covered_area'], ['neighborhood'], extra=False)
        self.assertEqual(deriva.weight_key(families['HGB (log)'][0]), 'modelo__sample_weight')
        self.assertEqual(deriva.weight_key(families['Ridge (log)'][0]), 'ridge__sample_weight')


class FamilyTests(unittest.TestCase):
    def test_evaluated_only_families_are_never_chosen(self):
        def fake_tune(name, estimator, grid, x, y, groups):
            score = -100.0 if name == 'LightGBM (log)' else -300.0
            return SimpleNamespace(best_score_=score, best_estimator_=name, best_params_={})

        families = {'HGB (log)': (None, None), 'LightGBM (log)': (None, None)}
        train = frame([{'id': 'a', 'grupo': 'g', 'precio_m2': 2000.0}])
        with mock.patch.object(evaluar, 'tune', fake_tune), \
                mock.patch.object(evaluar, 'candidates', lambda *a, **k: families):
            chosen, _, searches = evaluar.select(train, ['covered_area'], ['neighborhood'], extra=True)
        self.assertEqual(chosen, 'HGB (log)')
        self.assertIn('LightGBM (log)', searches)


if __name__ == '__main__':
    unittest.main()
