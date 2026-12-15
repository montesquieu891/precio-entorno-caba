"""Protocolo único: CV anidada sin fugas entre grupos, un MAE por modelo y prueba hacia adelante (datos ficticios)."""

import unittest
from unittest import mock

import numpy as np
import pandas as pd

from entrenamiento import evaluar


def synthetic(n=240, seed=0):
    rng = np.random.default_rng(seed)
    barrios = np.array(['Caballito', 'Almagro', 'Palermo', 'Flores'])
    b = barrios[rng.integers(4, size=n)]
    area = rng.uniform(30, 120, n)
    level = pd.Series(b).map({'Caballito': 2500, 'Almagro': 2300, 'Palermo': 3500, 'Flores': 2000}).to_numpy()
    m2 = level * np.exp(rng.normal(0, 0.1, n)) - 15 * (area - 60)
    df = pd.DataFrame({
        'id': [f'century21:{i}' for i in range(n)], 'neighborhood': b, 'rooms': rng.integers(1, 4, n),
        'covered_area': area, 'total_area_m2': area * 1.1, 'latitude': -34.6 + rng.normal(0, .02, n),
        'longitude': -58.44 + rng.normal(0, .02, n), 'age_years': rng.integers(0, 50, n).astype(float),
        'agency': np.where(rng.random(n) < .5, 'century21', 'zonaprop'), 'precio_m2': m2,
        'captured_at': pd.Timestamp('2026-11-07') + pd.to_timedelta(rng.integers(0, 30, n), unit='D'),
        'origen_captura': np.where(rng.random(n) < .4, 'incremental', 'stock'), 'entrena': True})
    df['price'] = df['precio_m2'] * df['covered_area']
    df['grupo'] = df['id']
    df.loc[:9, 'grupo'] = 'dup:a'  # una propiedad con varias copias
    df.loc[10:12, 'entrena'] = False
    return df


SMALL_GRIDS = {'Ridge (log)': {'regressor__ridge__alpha': [10]},
               'HGB (USD/m², pérdida absoluta)': [{'modelo__max_iter': [20]}],
               'HGB (log)': [{'regressor__modelo__max_iter': [20]}]}


def small_candidates(numeric, categorical, extra=False):
    full = ORIGINAL(numeric, categorical, extra=False)
    return {name: (est, SMALL_GRIDS[name]) for name, (est, _) in full.items()}


ORIGINAL = evaluar.candidates


class EvaluationProtocolTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(evaluar, 'candidates', small_candidates)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.df = synthetic()
        self.numeric, self.categorical = ['covered_area', 'total_area_m2', 'rooms', 'latitude', 'longitude',
                                          'age_years'], ['neighborhood', 'agency']

    def test_select_fits_only_training_rows_and_returns_a_family(self):
        seen = []
        original = evaluar.tune

        def spy(name, estimator, grid, x, y, groups):
            seen.append(len(x))
            return original(name, estimator, grid, x, y, groups)

        with mock.patch.object(evaluar, 'tune', spy):
            chosen, model, searches = evaluar.select(self.df, self.numeric, self.categorical)
        self.assertIn(chosen, SMALL_GRIDS)
        self.assertEqual(set(seen), {int(self.df['entrena'].sum())})
        self.assertEqual(set(searches), set(SMALL_GRIDS))

    def test_nested_cv_keeps_groups_in_one_fold_and_gives_one_prediction_per_row_and_model(self):
        oof = evaluar.nested_cv(self.df, self.numeric, self.categorical, progress=lambda _: None)
        self.assertTrue(oof.groupby('grupo')['fold'].nunique().eq(1).all())
        counts = oof.groupby('modelo')['id'].agg(['size', 'nunique'])
        self.assertTrue((counts['size'] == len(self.df)).all() and (counts['nunique'] == len(self.df)).all())
        self.assertIn('Procedimiento publicado', set(oof['modelo']))
        self.assertIn(evaluar.REFERENCE, set(oof['modelo']))
        report = evaluar.summarize_cv(oof, draws=50)
        for name, r in report['modelos'].items():
            self.assertEqual(r['todos']['n'], len(self.df))
            self.assertLessEqual(r['sin_errores_de_carga']['n'], len(self.df) - 3)
        procedure = report['modelos']['Procedimiento publicado']['todos']['mae']
        self.assertLess(procedure, report['modelos'][evaluar.REFERENCE]['todos']['mae'])

    def test_procedure_features_follow_the_ablation_and_derive_the_cover_ratio(self):
        numeric, categorical = evaluar.model_features(self.df)
        self.assertIn('ratio_cubierta', numeric)
        self.assertEqual(categorical, ['neighborhood'])
        x = evaluar.inputs(self.df.drop(columns='total_area_m2').head(2), numeric, categorical)
        self.assertTrue(x['ratio_cubierta'].isna().all())
        x = evaluar.inputs(self.df.head(2), numeric, categorical)
        self.assertAlmostEqual(x['ratio_cubierta'].iloc[0], 1 / 1.1)

    def test_rent_adds_expenses_per_m2_and_its_traits_only_when_they_have_data(self):
        rent = self.df.assign(moneda=np.where(np.arange(len(self.df)) % 4, 'ARS', 'USD'),
                              expenses=self.df['covered_area'] * 200.0, furnished=1.0, short_term=np.nan)
        numeric, categorical = evaluar.model_features(rent)
        self.assertIn('expensas_m2', numeric)
        self.assertIn('furnished', numeric)
        self.assertNotIn('short_term', numeric)   # sin ningún dato
        self.assertEqual(categorical, ['neighborhood', 'moneda'])
        self.assertAlmostEqual(evaluar.inputs(rent.head(1), numeric, categorical)['expensas_m2'].iloc[0], 200.0)
        sale_numeric, _ = evaluar.model_features(self.df.assign(expenses=1000.0, furnished=1.0))
        self.assertFalse({'expensas_m2', 'furnished', 'short_term'} & set(sale_numeric))
        self.assertTrue(evaluar.masked(rent, evaluar.BASIC_FIELDS)[['expenses', 'furnished']].isna().all().all())

    def test_masking_leaves_only_basic_fields(self):
        out = evaluar.masked(self.df, evaluar.BASIC_FIELDS)
        self.assertTrue(out['age_years'].isna().all())
        self.assertTrue(out['covered_area'].notna().all())

    def test_forward_test_trains_before_cut_and_tests_only_new_unseen_listings(self):
        cut = pd.Timestamp('2026-11-27')
        result = evaluar.forward_test(self.df, self.numeric, self.categorical, cut, draws=50)
        expected = self.df[(self.df['captured_at'] >= cut) & (self.df['origen_captura'] == 'incremental')]
        self.assertEqual(result['entrenamiento'], int((self.df['captured_at'] < cut).sum()))
        self.assertEqual(result['procedimiento']['n'], len(expected))
        self.assertIn('ic95', result['vs_referencia'])

    def test_forward_test_reports_how_often_new_listings_would_alert(self):
        cal = {'global': np.sort(np.random.default_rng(0).normal(0, 0.1, 500)), 'por_fuente': {}}
        result = evaluar.forward_test(self.df, self.numeric, self.categorical, pd.Timestamp('2026-11-27'), 50, cal)
        check = result['calibracion_alerta']
        rate = check['p_menor_0.10']
        self.assertTrue(0 <= rate['proporcion'] <= 1)
        self.assertLessEqual(rate['ic95'][0], rate['proporcion'])
        self.assertIn(check['metodo_elegido'], evaluar.ALERT_CALIBRATIONS)
        self.assertEqual(rate, check['por_metodo'][check['metodo_elegido']]['p_menor_0.10'])

    def test_forward_alert_leaves_out_probable_load_errors(self):
        frame = pd.DataFrame({'precio_m2': [100.0, 1.0, 100.0], 'agency': 'a', 'entrena': [True, False, True]})
        cal = {'global': np.sort(np.random.default_rng(0).normal(0, 0.1, 500)), 'por_fuente': {}}
        with mock.patch.object(evaluar, 'recent_calibration', return_value=None):
            check = evaluar.forward_alert(frame, np.full(3, 100.0), cal, None, None, [], [])
        self.assertEqual(check['p_menor_0.05']['proporcion'], 0.0)  # el error de carga, muy por debajo, no cuenta
        self.assertEqual(set(check['por_metodo']), {'cv'})


    def test_wilson_interval(self):
        self.assertEqual(evaluar.wilson(0, 0), [None, None])
        low, high = evaluar.wilson(10, 100)
        self.assertTrue(low < 0.10 < high)

    def test_cluster_bootstrap_interval_contains_the_mean(self):
        frame = pd.DataFrame({'grupo': list('aabbccddee') * 3, 'v': np.arange(30.0)})
        low, high = evaluar.cluster_bootstrap(frame, 'v', draws=200)
        self.assertLess(low, frame['v'].mean())
        self.assertGreater(high, frame['v'].mean())

    def test_spatial_cells_group_listings_without_pin_by_barrio(self):
        df = self.df.head(3).copy()
        df.loc[0, ['latitude', 'longitude']] = np.nan
        cells = evaluar.spatial_cells(df)
        self.assertEqual(cells[0], 'b' + df.loc[0, 'neighborhood'])
        self.assertTrue(cells[1].startswith('c'))

def rates(proportion, anticonservative):
    return {f'p_menor_{a:.2f}': {'proporcion': proportion * a / 0.05, 'esperado': a, 'ic95': [0, 1],
                                 'anticonservadora': anticonservative} for a in (0.05, 0.10)}


class AlertCalibrationTests(unittest.TestCase):
    def test_the_calibration_that_overshoots_the_promise_least_wins_and_cv_breaks_ties(self):
        choose = evaluar.choose_alert
        self.assertEqual(choose({'cv': rates(0.05, False), 'reciente': rates(0.05, False)}), 'cv')
        self.assertEqual(choose({'cv': rates(0.045, False), 'reciente': rates(0.03, False)}), 'cv')
        self.assertEqual(choose({'cv': rates(0.064, False), 'reciente': rates(0.056, False)}), 'reciente')
        self.assertEqual(choose({'cv': rates(0.07, True), 'reciente': rates(0.09, True)}), 'cv')
        self.assertEqual(choose({'cv': rates(0.07, True)}), 'cv')

    def test_a_calibration_with_a_wider_lower_tail_alerts_less(self):
        rng = np.random.default_rng(0)
        residual = rng.normal(0, 0.15, 2000)  # los avisos nuevos se dispersan más que los residuos de la CV
        narrow = {'global': np.sort(rng.normal(0, 0.10, 3000)), 'por_fuente': {}}
        matching = {'global': np.sort(rng.normal(0, 0.15, 800)), 'por_fuente': {}}
        check = evaluar.alert_calibration(residual, np.full(2000, 'a'), {'cv': narrow, 'reciente': matching})
        self.assertTrue(check['por_metodo']['cv']['p_menor_0.05']['anticonservadora'])
        self.assertEqual(check['metodo_elegido'], 'reciente')
        self.assertFalse(check['p_menor_0.05']['anticonservadora'])

    def test_recent_calibration_uses_only_new_listings_after_the_inner_cut_without_load_errors(self):
        df = synthetic(400, seed=3)
        df['captured_at'] = pd.Timestamp('2026-11-01') + pd.to_timedelta(np.arange(400) % 30, unit='D')
        df['origen_captura'] = 'incremental'
        numeric, categorical = ['covered_area', 'total_area_m2', 'rooms', 'age_years'], ['neighborhood']
        estimator = small_candidates(numeric, categorical)['Ridge (log)'][0]
        cal = evaluar.recent_calibration(estimator, df, numeric, categorical)
        cut, _, after = evaluar.deriva.inner_split(df, evaluar.with_neighbor_split)
        self.assertEqual(len(cal['global']), int(after['entrena'].sum()))
        self.assertTrue(np.all(np.diff(cal['global']) >= 0))
        self.assertEqual(cal['por_fuente'], {})
        self.assertIsNone(evaluar.recent_calibration(estimator, df.iloc[:20], numeric, categorical))

    def test_report_lists_each_calibration_and_the_chosen_one(self):
        check = {**rates(0.05, False), 'metodo_elegido': 'reciente',
                 'por_metodo': {'cv': rates(0.07, True), 'reciente': rates(0.05, False)}}
        text = ''.join(evaluar.alert_lines(check))
        self.assertIn('calibración `cv`', text)
        self.assertIn('elegida: `reciente`', text)
        self.assertIn('más falsas gangas', text)
        self.assertIn('p menor 0.05: 5.0%', ''.join(evaluar.alert_lines(rates(0.05, False))))


if __name__ == '__main__':
    unittest.main()
