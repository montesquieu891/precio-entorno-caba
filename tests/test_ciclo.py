"""Ciclo de reentrenamiento: corte hacia adelante, compuerta campeón/retador, curva de aprendizaje y deriva (datos ficticios)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from entrenamiento import ciclo, evaluar
from test_evaluar import small_candidates, synthetic


def calibration_check(anticonservative=False):
    return {'p_menor_0.10': {'anticonservadora': anticonservative}}


class GateTests(unittest.TestCase):
    def test_gate_needs_significant_gain_no_worse_source_and_calibrated_alert(self):
        good = {'delta_mae': -30.0, 'ic95': [-50.0, -10.0]}
        fine = {'zonaprop': {'empeora': False}}
        self.assertTrue(ciclo.gate(good, fine, calibration_check())['aprobado'])
        self.assertFalse(ciclo.gate({'delta_mae': -5.0, 'ic95': [-20.0, 8.0]}, fine, calibration_check())['aprobado'])
        self.assertFalse(ciclo.gate(good, {'remax': {'empeora': True}}, calibration_check())['aprobado'])
        self.assertFalse(ciclo.gate(good, fine, calibration_check(True))['aprobado'])

    def test_by_source_flags_a_source_that_gets_worse_beyond_tolerance(self):
        test = pd.DataFrame({'agency': ['a'] * 40 + ['b'] * 40, 'precio_m2': 1000.0})
        champion = np.full(80, 1100.0)
        challenger = np.r_[np.full(40, 1050.0), np.full(40, 1200.0)]  # mejora en a, empeora 100 % en b
        out = ciclo.by_source(test, challenger, champion)
        self.assertFalse(out['a']['empeora'])
        self.assertTrue(out['b']['empeora'])

    def test_psi_is_zero_for_same_distribution_and_large_for_a_shift(self):
        rng = np.random.default_rng(0)
        base = rng.normal(0, 1, 5000)
        self.assertLess(ciclo.psi(base, rng.normal(0, 1, 5000)), 0.02)
        self.assertGreater(ciclo.psi(base, rng.normal(1.5, 1, 5000)), 0.25)
        self.assertIsNone(ciclo.psi([1, 1, 1], [1, 2]))


class ForwardTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(evaluar, 'candidates', small_candidates)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.df = synthetic(300)

    def test_forward_split_excludes_what_the_champion_trained_on(self):
        last = self.df.loc[self.df['origen_captura'].eq('incremental'), 'captured_at'].max().normalize()
        champion = {'ids_entrenamiento': list(self.df['id'].iloc[:150]), 'report': {'fecha_utc': '2026-11-01'}}
        cut, train, test, exclusions = ciclo.forward_split(self.df, 10, champion)
        self.assertEqual(cut, last - pd.Timedelta(days=10))
        self.assertTrue((train['captured_at'] < cut).all())
        self.assertTrue(test['origen_captura'].eq('incremental').all())
        self.assertFalse(test['id'].isin(champion['ids_entrenamiento']).any())
        self.assertIn('vistos_por_el_campeon', exclusions)

    def test_old_champion_without_ids_excludes_by_training_date(self):
        champion = {'report': {'fecha_utc': '2026-11-20T00:00:00+00:00'}}
        seen = ciclo.seen_by_champion(self.df, champion)
        self.assertTrue((self.df.loc[seen, 'captured_at'] <= pd.Timestamp('2026-11-20')).all())

    def test_compare_without_champion_uses_comparables_and_reports_curve_and_drift(self):
        result = ciclo.compare(self.df, 12, None, draws=50)
        self.assertEqual(result['contra'], 'comparables')
        self.assertEqual([p['fraccion'] for p in result['curva_de_aprendizaje']], list(ciclo.SHARES))
        self.assertIn('psi', result['deriva'])
        self.assertIn('aprobado', result['compuerta'])


class CycleRunTests(unittest.TestCase):
    def test_skips_training_when_there_are_not_enough_new_listings(self):
        frame = synthetic(50)
        with tempfile.TemporaryDirectory() as tmp:
            registry, state = Path(tmp) / 'modelos.jsonl', Path(tmp) / 'ciclo.json'
            registry.write_text(json.dumps({'estado': 'rechazado', 'datos_hasta': '2026-12-31'}) + '\n',
                                encoding='utf-8')
            with mock.patch.multiple(ciclo, REGISTRY=registry, STATE=state), \
                    mock.patch.object(ciclo.ds, 'build', return_value=(frame, {'avisos': 50})), \
                    mock.patch.object(ciclo.ds, 'read_store'), mock.patch.object(ciclo.ds, 'capture_origins'), \
                    mock.patch.object(ciclo, 'load_osm'):
                ciclo.main([])
            entry = json.loads(state.read_text(encoding='utf-8'))
            self.assertEqual(len(registry.read_text(encoding='utf-8').splitlines()), 2)
        self.assertEqual(entry['estado'], 'sin_cambios')
        self.assertEqual(entry['nuevos_desde_ultimo_ciclo'], 0)


if __name__ == '__main__':
    unittest.main()
