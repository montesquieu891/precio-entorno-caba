"""Servicio único de valuación: índice por barrio, errores de carga, alertas por inmueble y lectura en la web
(datos ficticios)."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from actores.analytics.src import negocio
from actores.analytics.src.entrada import area_medians, load_error_flags
from precio_entorno import valuaciones
from precio_entorno.alertas import dedupe, group
from precio_entorno.servidor.recursos import Valuaciones


class IndexTests(unittest.TestCase):
    def test_small_barrios_shrink_toward_the_city_and_large_ones_barely_move(self):
        means = np.log([1000.0, 2000.0, 3000.0, 4000.0])
        variances = np.array([1e-5, 1e-5, 1e-5, 0.5])          # el último barrio casi no tiene avisos
        shrunk, post_var, weight = valuaciones.shrink(means, variances)
        np.testing.assert_allclose(shrunk[:3], means[:3], atol=1e-3)
        self.assertLess(abs(shrunk[3] - np.mean(shrunk[:3])), abs(means[3] - np.mean(shrunk[:3])))
        self.assertTrue(((weight > 0) & (weight <= 1)).all())
        self.assertTrue((post_var <= variances).all())

    def test_no_spread_between_barrios_pulls_everyone_to_the_same_value(self):
        shrunk, _, weight = valuaciones.shrink(np.log([2000.0, 2010.0, 1990.0]), np.array([0.05, 0.05, 0.05]))
        np.testing.assert_allclose(weight, 0.0)
        self.assertAlmostEqual(np.ptp(shrunk), 0.0)

    def test_standard_unit_is_unfurnished_long_term_with_median_expenses_per_m2(self):
        frame = pd.DataFrame({'covered_area': [40.0, 50.0, 100.0, 60.0], 'total_area_m2': [44.0, 55.0, 110.0, 66.0],
                              'age_years': [10, 20, 30, 0], 'expenses': [40_000.0, 100_000.0, 300_000.0, 0.0]})
        unit = valuaciones.standard_unit(frame)
        self.assertEqual((unit['furnished'], unit['short_term']), (0.0, 0.0))
        self.assertAlmostEqual(unit['expenses'], 50 * 2000.0)   # mediana de 1.000, 2.000 y 3.000 por m²; el 0 no cuenta
        self.assertTrue(np.isnan(valuaciones.standard_unit(frame.drop(columns='expenses'))['expenses']))

    def test_bootstrap_counts_a_building_once_not_once_per_unit(self):
        rng = np.random.default_rng(0)
        values = np.r_[np.full(50, 1.0), np.full(50, 0.0)]
        by_unit = valuaciones.bootstrap_mean(values, np.arange(100), 2000, rng)
        by_building = valuaciones.bootstrap_mean(values, np.r_[np.zeros(50), np.ones(50)], 2000, rng)
        self.assertGreater(by_building, 10 * by_unit)


class LoadErrorTests(unittest.TestCase):
    def test_training_medians_flag_an_area_that_is_impossible_for_its_barrio(self):
        train = pd.DataFrame({'neighborhood': ['Palermo'] * 3, 'rooms': [1, 1, 1], 'covered_area': [30.0, 35.0, 40.0]})
        batch = pd.DataFrame({'neighborhood': ['Palermo', 'Palermo'], 'rooms': [1, 1], 'covered_area': [323.0, 38.0],
                              'price': [110_000, 120_000]})
        flags = load_error_flags(batch, area_medians(train))
        self.assertEqual(flags['error_de_carga'].tolist(), [True, False])
        self.assertTrue(flags.loc[0, 'superficie_2_5_comparables'])

    def test_a_probable_load_error_gets_no_reading_even_far_below_the_reference(self):
        clean = pd.DataFrame({'id': ['a', 'b'], 'precio_m2_usd': [500.0, 500.0]})
        predictions = pd.DataFrame({'id': ['a', 'b'], 'neighborhood': ['Palermo'] * 2,
                                    'referencia_publicacion_usd_m2': [3000.0, 3000.0],
                                    'referencia_publicacion_usd': [150_000.0, 150_000.0],
                                    'barrio_no_visto': [False, False], 'probable_error_de_carga': [True, False]})
        table = negocio.compare_with_reference(clean, predictions).set_index('id')
        self.assertEqual(table.loc['a', 'lectura'], 'sin lectura')
        self.assertEqual(table.loc['b', 'lectura'], 'debajo de la referencia')


class AlertDedupTests(unittest.TestCase):
    def alert(self, listing, url=None):
        return {'busqueda': 1, 'aviso': listing, 'barrio': 'Caballito', 'precio': 100_000, 'moneda': 'USD',
                'superficie_m2': 50, 'ambientes': 2, 'url': url or f'https://ejemplo.test/{listing}'}

    def test_same_property_in_two_portals_is_one_alert_with_the_other_link(self):
        kept, dropped = dedupe([self.alert('zonaprop:2'), self.alert('remax:1')], set(),
                               {'zonaprop:2': 'inm:x', 'remax:1': 'inm:x'})
        self.assertEqual((len(kept), dropped), (1, 1))
        self.assertEqual(kept[0]['aviso'], 'remax:1')
        self.assertEqual(kept[0]['tambien_en'], ['https://ejemplo.test/zonaprop:2'])
        self.assertIn('también en', group(kept)[0]['html'])

    def test_a_property_the_search_already_received_does_not_alert_again(self):
        kept, dropped = dedupe([self.alert('zonaprop:9')], {(1, 'century21:3')},
                               {'zonaprop:9': 'inm:y', 'century21:3': 'inm:y'})
        self.assertEqual((kept, dropped), ([], 1))

    def test_without_a_matcher_nothing_changes(self):
        alerts = [self.alert('a'), self.alert('b')]
        self.assertEqual(dedupe(alerts, set(), {}), (alerts, 0))


class WebReadingTests(unittest.TestCase):
    def test_valuations_are_served_per_operation_and_only_with_real_data(self):
        venta = {'modelo_version': 'v', 'generado_utc': '2026-12-12', 'avisos': {'x:1': {'lectura': 'cerca'}},
                 'indice': {'unidad': {'texto': 'u', 'moneda': 'USD'}, 'barrios': {'Palermo': {'valor_m2': 2900}}}}
        alquiler = {'modelo_version': 'a', 'generado_utc': '2026-12-12', 'cotizacion': {'ars_por_usd': 1629.0},
                    'avisos': {'y:1': {'lectura': 'cerca', 'moneda': 'USD'}},
                    'indice': {'unidad': {'texto': 'u', 'moneda': 'ARS', 'por_mes': True}, 'barrios': {}}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'venta.json').write_text(json.dumps(venta), encoding='utf-8')
            (folder / 'alquiler.json').write_text(json.dumps(alquiler), encoding='utf-8')
            source = Valuaciones(folder)
            self.assertEqual(source.for_listing('x:1', 'real', 'venta')['modelo_version'], 'v')
            self.assertIsNone(source.for_listing('x:1', 'demo', 'venta'))
            self.assertIsNone(source.for_listing('x:1', 'real', 'alquiler'))
            self.assertEqual(source.for_listing('y:1', 'real', 'alquiler')['cotizacion']['ars_por_usd'], 1629.0)
            self.assertEqual(source.index('real', 'venta', 'USD')['barrios']['Palermo']['valor_m2'], 2900)
            self.assertIsNone(source.index('real', 'venta', 'ARS'))
            self.assertIsNotNone(source.index('real', 'alquiler', 'ARS'))
            self.assertIsNone(source.index('real', 'alquiler', 'USD'))
            self.assertIsNone(Valuaciones(folder / 'otra').data())

if __name__ == '__main__':
    unittest.main()
