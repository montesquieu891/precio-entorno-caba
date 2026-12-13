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
                    mock.patch.object(ciclo.ds, 'assemble', return_value=(frame, {'avisos': 50})), \
                    mock.patch.object(ciclo, 'matcher_precision', return_value=None), \
                    mock.patch.object(ciclo, 'load_champion', return_value=None):
                ciclo.main([])
            entry = json.loads(state.read_text(encoding='utf-8'))
            self.assertEqual(len(registry.read_text(encoding='utf-8').splitlines()), 2)
        self.assertEqual(entry['estado'], 'sin_cambios')
        self.assertEqual(entry['nuevos_desde_ultimo_ciclo'], 0)
        self.assertEqual(entry['operacion'], 'venta')

    def test_rentals_keep_their_own_state_and_do_not_reuse_the_sale_cut(self):
        frame = synthetic(50)
        with tempfile.TemporaryDirectory() as tmp:
            registry, state = Path(tmp) / 'modelos.jsonl', Path(tmp) / 'ciclo.json'
            registry.write_text(json.dumps({'estado': 'rechazado', 'datos_hasta': '2026-12-31'}) + '\n',
                                encoding='utf-8')
            with mock.patch.multiple(ciclo, REGISTRY=registry, STATE=state), \
                    mock.patch.object(ciclo.ds, 'assemble', return_value=(frame, {'avisos': 50})), \
                    mock.patch.object(ciclo, 'load_champion', return_value=None):
                ciclo.main(['--operacion', 'alquiler', '--minimo-nuevos', '100'])
            entry = json.loads((Path(tmp) / 'ciclo-alquiler.json').read_text(encoding='utf-8'))
            self.assertFalse(state.exists())
        self.assertEqual((entry['operacion'], entry['estado']), ('alquiler', 'sin_cambios'))
        # La línea vieja sin operación es de venta: alquiler cuenta todos sus avisos aptos.
        self.assertEqual(entry['nuevos_desde_ultimo_ciclo'], int(frame['entrena'].sum()))
        self.assertNotIn('entidades', entry['monitores'])

    def test_a_dataset_that_breaks_the_contract_is_recorded_as_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state = Path(tmp) / 'modelos.jsonl', Path(tmp) / 'ciclo.json'
            with mock.patch.multiple(ciclo, REGISTRY=registry, STATE=state), \
                    mock.patch.object(ciclo.ds, 'assemble', side_effect=ValueError('La base no cumple el contrato')):
                ciclo.main([])
            entry = json.loads(state.read_text(encoding='utf-8'))
        self.assertEqual(entry['estado'], 'error')
        self.assertIn('contrato', entry['error'])


class FreshTests(unittest.TestCase):
    def test_a_champion_trained_on_everything_leaves_nothing_fresh(self):
        df = synthetic(60)
        champion = {'ids_entrenamiento': list(df['id'].iloc[:50]), 'report': {'fecha_utc': '2026-11-01'}}
        self.assertEqual(ciclo.count_fresh(df, None, champion), 10)
        self.assertEqual(ciclo.count_fresh(df, None, None), int(df['entrena'].sum()))  # sin errores de carga
        late = df['captured_at'].max()
        self.assertEqual(ciclo.count_fresh(df, late, champion), 0)

    def test_too_few_new_listings_is_a_wait_not_a_failure(self):
        frame = synthetic(50)
        with tempfile.TemporaryDirectory() as tmp:
            registry, state = Path(tmp) / 'modelos.jsonl', Path(tmp) / 'ciclo.json'
            with mock.patch.multiple(ciclo, REGISTRY=registry, STATE=state, WORK=Path(tmp) / 'ciclo'), \
                    mock.patch.object(ciclo.ds, 'assemble', return_value=(frame, {'avisos': 50})), \
                    mock.patch.object(ciclo, 'matcher_precision', return_value=None), \
                    mock.patch.object(ciclo, 'load_champion', return_value=None), \
                    mock.patch.object(ciclo, 'compare', side_effect=ciclo.FewNewListings('Solo 8 avisos nuevos')):
                ciclo.main(['--minimo-nuevos', '0'])
            entry = json.loads(state.read_text(encoding='utf-8'))
        self.assertEqual(entry['estado'], 'pocos_nuevos')
        self.assertNotIn('error', entry)


class MonitorTests(unittest.TestCase):
    def test_quality_flags_only_rules_that_rose_more_than_two_points(self):
        summary = {'avisos': 1000, 'errores_de_carga': {'fuera_del_entrenamiento': 30},
                   'contrato': {'blandas': {'pin_fuera_del_barrio': 60, 'pin_impreciso': 12}}}
        previous = {'monitores': {'calidad': {'porcentajes': {'errores_de_carga': 2.5, 'pin_fuera_del_barrio': 1.5,
                                                               'pin_impreciso': 1.0}}}}
        out = ciclo.data_quality(summary, previous)
        self.assertEqual(out['porcentajes'], {'errores_de_carga': 3.0, 'pin_fuera_del_barrio': 6.0, 'pin_impreciso': 1.2})
        self.assertEqual(out['subas'], {'pin_fuera_del_barrio': [1.5, 6.0]})
        self.assertEqual(ciclo.data_quality(summary)['subas'], {})

    def test_gate_also_needs_both_range_tails_within_tolerance(self):
        good = {'delta_mae': -30.0, 'ic95': [-50.0, -10.0]}
        fine = {'zonaprop': {'empeora': False}}
        self.assertTrue(ciclo.gate(good, fine, calibration_check(), {'dentro_de_tolerancia': True})['aprobado'])
        refused = ciclo.gate(good, fine, calibration_check(), {'dentro_de_tolerancia': False})
        self.assertEqual((refused['aprobado'], refused['rango_calibrado']), (False, False))

    def test_more_data_helps_only_beyond_the_spread_between_repeats(self):
        curve = [{'fraccion': 0.75, 'mae': 420.0, 'desvio': 6.0}, {'fraccion': 1.0, 'mae': 410.0, 'desvio': 0.0}]
        self.assertTrue(ciclo.more_data_helps(curve))
        curve[0]['desvio'] = 15.0
        self.assertFalse(ciclo.more_data_helps(curve))
        self.assertIsNone(ciclo.more_data_helps(curve[:1]))

    def test_champion_coverage_counts_only_listings_that_show_a_range(self):
        n = 40
        served = pd.DataFrame({'rango_bajo_usd_m2': np.full(n, 900.0), 'rango_alto_usd_m2': np.full(n, 1100.0),
                               'rango_confiable': [True] * 30 + [False] * 10})
        y = np.r_[np.full(3, 800.0), np.full(27, 1000.0), np.full(10, 5000.0)]
        out = ciclo.champion_coverage(served, y)
        self.assertEqual((out['n'], out['debajo'], out['encima']), (30, 0.1, 0.0))
        self.assertIsNone(ciclo.champion_coverage(served.iloc[:20], y[:20]))


if __name__ == '__main__':
    unittest.main()
