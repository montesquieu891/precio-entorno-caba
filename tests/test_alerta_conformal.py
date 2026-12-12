"""Alerta contra falsas gangas: p-valor conformal y Benjamini–Hochberg (simulaciones con datos ficticios)."""

import unittest

import numpy as np
import pandas as pd

from actores.analytics.src import negocio


class ConformalAlertTests(unittest.TestCase):
    def test_conformal_p_is_valid_under_exchangeability(self):
        rng = np.random.default_rng(0)
        cal = {'global': np.sort(rng.normal(0, 0.15, 2000)), 'por_fuente': {}}
        new = rng.normal(0, 0.15, 20000)
        p = negocio.conformal_p(new, np.full(len(new), 'x'), cal)
        for alpha in (0.05, 0.10):
            self.assertAlmostEqual(float((p <= alpha).mean()), alpha, delta=0.01)

    def test_conformal_p_uses_the_listing_source_when_available(self):
        cal = {'global': np.array([-1.0, 0.0, 1.0]), 'por_fuente': {'a': np.array([-0.1, 0.0, 0.1])}}
        p = negocio.conformal_p([-0.5, -0.5], ['a', 'b'], cal)
        self.assertEqual(p.tolist(), [0.25, 0.5])

    def test_bh_controls_false_discoveries_on_average(self):
        rng = np.random.default_rng(1)
        cal = {'global': np.sort(rng.normal(0, 0.15, 3000)), 'por_fuente': {}}
        fdp = []
        for _ in range(200):
            null = rng.normal(0, 0.15, 180)
            anomalies = rng.normal(-0.7, 0.1, 20)
            p = negocio.conformal_p(np.r_[null, anomalies], np.full(200, 'x'), cal)
            reject = negocio.benjamini_hochberg(p, 0.10)
            fdp.append(reject[:180].sum() / max(reject.sum(), 1))
        self.assertLessEqual(float(np.mean(fdp)), 0.10 + 0.02)

    def test_bh_ignores_missing_p_values(self):
        reject = negocio.benjamini_hochberg(np.array([0.001, np.nan, 0.9]), 0.10)
        self.assertEqual(reject.tolist(), [True, False, False])
        self.assertFalse(negocio.benjamini_hochberg(np.array([np.nan]), 0.1).any())

    def test_below_reference_needs_both_practical_size_and_significance(self):
        clean = pd.DataFrame({'id': ['a:1', 'a:2', 'a:3'], 'precio_m2_usd': [1500.0, 2350.0, 1500.0]})
        predictions = pd.DataFrame({'id': ['a:1', 'a:2', 'a:3'], 'neighborhood': 'Caballito',
                                    'referencia_publicacion_usd_m2': [2500.0, 2500.0, 2500.0],
                                    'referencia_publicacion_usd': 1.0, 'barrio_no_visto': [False, False, True]})
        rng = np.random.default_rng(2)
        cal = {'global': np.sort(rng.normal(0, 0.1, 1000)), 'por_fuente': {}}
        table = negocio.compare_with_reference(clean, predictions, calibration=cal).set_index('id')
        self.assertEqual(table.loc['a:1', 'lectura'], negocio.LABELS[0])   # −40 % y significativo
        self.assertEqual(table.loc['a:2', 'lectura'], negocio.LABELS[1])   # −6 %: cerca
        self.assertEqual(table.loc['a:3', 'lectura'], negocio.LABELS[3])   # barrio no visto
        self.assertTrue(np.isnan(table.loc['a:3', 'p_valor_conformal']))
        wide = {'global': np.sort(rng.normal(0, 2.0, 1000)), 'por_fuente': {}}
        noisy = negocio.compare_with_reference(clean, predictions, calibration=wide).set_index('id')
        self.assertEqual(noisy.loc['a:1', 'lectura'], negocio.LABELS[1])  # −40 % pero no significativo


if __name__ == '__main__':
    unittest.main()
