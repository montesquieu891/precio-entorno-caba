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
        rate = result['calibracion_alerta']['p_menor_0.10']
        self.assertTrue(0 <= rate['proporcion'] <= 1)
        self.assertLessEqual(rate['ic95'][0], rate['proporcion'])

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


if __name__ == '__main__':
    unittest.main()
