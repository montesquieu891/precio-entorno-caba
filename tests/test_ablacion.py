"""Ablación por grupos y variables candidatas con el protocolo agrupado (datos ficticios)."""

import unittest
from unittest import mock

import numpy as np
import pandas as pd

from entrenamiento import ablacion, evaluar
from test_evaluar import small_candidates, synthetic


class AblationTests(unittest.TestCase):
    def test_reports_each_group_permutation_and_candidate_with_paired_intervals(self):
        groups = {'barrio': ['neighborhood'], 'coordenadas': ['latitude', 'longitude']}
        new = {'log_area': ('numeric', lambda d: np.log(d['covered_area']))}
        with mock.patch.object(evaluar, 'candidates', small_candidates), \
                mock.patch.object(ablacion, 'candidates', small_candidates), \
                mock.patch.object(ablacion, 'GROUPS', groups), mock.patch.object(ablacion, 'NEW_FEATURES', new):
            report = ablacion.run(synthetic(200), 'HGB (log)', {}, 50, pd.Timestamp('2026-11-27'))
        self.assertEqual(set(report['ablacion']), set(groups))
        self.assertEqual(set(report['permutacion_de_grupo']), set(groups))
        barrio = report['ablacion']['barrio']
        self.assertAlmostEqual(barrio['delta_mae'], barrio['mae'] - report['mae_completo'], delta=0.2)
        self.assertEqual(len(barrio['ic95']), 2)
        self.assertIn('hacia_adelante', report['candidatas']['log_area'])
        self.assertIn('vecinos', report['candidatas'])
        self.assertEqual(report['faltantes_pct']['covered_area'], 0.0)


if __name__ == '__main__':
    unittest.main()
