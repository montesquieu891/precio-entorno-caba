"""Contratos de persistencia e inferencia con avisos exclusivamente ficticios."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from unittest import mock

from actores.analytics.src import inferencia
from actores.analytics.src.inferencia import load, predict_clean
from entrenamiento import evaluar
from entrenamiento.entrenar import PROCEDURE, alert_calibration_for, calibration, predict, save, train
from test_comparar_modelos import synthetic

FAST = {'Ridge (log)': {'regressor__ridge__alpha': [10]},
        'HGB (USD/m², pérdida absoluta)': [{'modelo__max_iter': [30]}],
        'HGB (log)': [{'regressor__modelo__max_iter': [30]}]}
ORIGINAL = evaluar.candidates


def fast_candidates(numeric, categorical, extra=False):
    return {name: (est, FAST[name]) for name, (est, _) in ORIGINAL(numeric, categorical, extra=False).items()}


def evaluation():
    score = {'mae': 100.0, 'mae_ic95': [90.0, 110.0], 'mdape_pct': 5.0, 'dentro_20_pct': 0.9}
    names = [PROCEDURE, 'Mediana de comparables', 'Procedimiento · solo campos básicos',
             'Procedimiento · básicos + entorno']
    return {'generado_utc': '2026-12-10', 'cv_anidada': {'modelos': {n: {'todos': score} for n in names}},
            'hacia_adelante': {'corte': '2026-11-29'}}


def fake_oof(df, sources=('ficticio',)):
    rng = np.random.default_rng(1)
    return pd.DataFrame({'modelo': PROCEDURE, 'entrena': True, 'agency': np.resize(sources, len(df)),
                         'precio_m2': df['precio_m2'].to_numpy(),
                         'estimacion': df['precio_m2'].to_numpy() * np.exp(rng.normal(0, 0.1, len(df)))})


def published(folder):
    """Hace de cuenta que el modelo guardado en `folder` es el publicado en la carpeta del Actor."""
    return mock.patch.multiple(inferencia, MODELO=folder / 'modelo.joblib', EVALUACION=folder / 'evaluacion.json')


class InferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = synthetic(20).assign(entrena=True)
        cls.df.loc[0, 'entrena'] = False
        refs = {'dist_transporte_m': ('nearest', np.array([[-34.6, -58.43]]))}
        with mock.patch.object(evaluar, 'candidates', fast_candidates):
            cls.bundle, cls.report = train(cls.df, fake_oof(cls.df), evaluation(), refs)

    def test_bundle_carries_procedure_calibration_poi_and_training_ids(self):
        self.assertIn(self.report['familia'], FAST)
        self.assertEqual(self.report['mae_procedimiento_cv'], 100.0)
        self.assertEqual(self.report['avisos_excluidos_por_error_de_carga'], 1)
        self.assertNotIn(self.df.loc[0, 'id'], self.bundle['ids_entrenamiento'])
        self.assertIn('dist_transporte_m', self.bundle['referencias_poi'])
        cal = self.bundle['calibracion']['global']
        self.assertTrue(np.all(np.diff(cal) >= 0))
        out = predict(self.bundle, self.df)
        self.assertTrue(out['en_entrenamiento'].iloc[1:].all() and not out['en_entrenamiento'].iloc[0])

    def test_inference_recomputes_environment_from_the_artifact_points(self):
        df = self.df.iloc[:3].copy()
        df['dist_transporte_m'] = np.nan
        with mock.patch.object(self.bundle['model'], 'predict', wraps=self.bundle['model'].predict) as spy:
            predict(self.bundle, df)
        x = spy.call_args.args[0]
        if 'dist_transporte_m' in x:
            self.assertTrue(x['dist_transporte_m'].notna().all())

    def test_bundle_uses_the_alert_calibration_the_forward_test_chose(self):
        self.assertEqual(self.report['alerta']['calibracion'], 'cv')
        oof = fake_oof(self.df)
        recent = {'global': np.array([-0.2, 0.0, 0.1]), 'por_fuente': {}}
        with mock.patch('entrenamiento.entrenar.recent_calibration', return_value=recent):
            self.assertEqual(alert_calibration_for('reciente', oof, None, self.df, [], []), (recent, 'reciente'))
            self.assertEqual(alert_calibration_for('cv', oof, None, self.df, [], [])[1], 'cv')
        with mock.patch('entrenamiento.entrenar.recent_calibration', return_value=None):
            cal, method = alert_calibration_for('reciente', oof, None, self.df, [], [])
        self.assertEqual(method, 'cv')  # sin avisos nuevos suficientes vuelve a los residuos fuera de pliegue
        self.assertEqual(len(cal['global']), len(self.df))

    def test_training_from_a_csv_passes_real_dates_to_the_recent_calibration(self):
        df = self.df.assign(captured_at='2026-12-01 10:00:00')  # como llega del CSV
        seen = []

        def spy(model, frame, numeric, categorical):
            seen.append(pd.api.types.is_datetime64_any_dtype(frame['captured_at']))

        chosen = {**evaluation(), 'hacia_adelante': {'calibracion_alerta': {'metodo_elegido': 'reciente'}}}
        refs = {'dist_transporte_m': ('nearest', np.array([[-34.6, -58.43]]))}
        with mock.patch.object(evaluar, 'candidates', fast_candidates), \
                mock.patch('entrenamiento.entrenar.recent_calibration', side_effect=spy):
            _, report = train(df, fake_oof(df), chosen, refs)
        self.assertEqual(seen, [True])
        self.assertEqual(report['alerta']['calibracion'], 'cv')  # el espía no devuelve residuos: vuelve a `cv`

    def test_calibration_by_source_needs_enough_residuals(self):
        df = synthetic(60)
        cal = calibration(fake_oof(df, ('a', 'a', 'b')), min_n=150)
        self.assertEqual(set(cal['por_fuente']), {'a'})
        self.assertEqual(len(cal['global']), len(df))

    def test_roundtrip_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            save(self.bundle, self.report, out)
            with published(out):
                restored = load()
            np.testing.assert_allclose(predict(self.bundle, self.df)['referencia_publicacion_usd_m2'],
                                       predict(restored, self.df)['referencia_publicacion_usd_m2'])
            with (out / 'modelo.joblib').open('ab') as stream:
                stream.write(b'alterado')
            with published(out), self.assertRaisesRegex(ValueError, 'huella'):
                load()

    def test_unseen_category_and_missing_optional_features(self):
        df = self.df.iloc[:2].drop(columns=['latitude', 'longitude', 'agency']).copy()
        df['neighborhood'] = 'Barrio ficticio nuevo'
        out = predict(self.bundle, df)
        self.assertTrue(out['barrio_no_visto'].all())
        self.assertTrue((out['variables_numericas_faltantes'] >= 2).all())
        self.assertTrue(np.isfinite(out['referencia_publicacion_usd_m2']).all())

    def test_rejects_invalid_schema_currency_and_operation(self):
        for field, value in [('covered_area', 0), ('rooms', np.inf), ('currency', 'ARS'),
                             ('operation', 'alquiler'), ('neighborhood', None)]:
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    predict(self.bundle, self.df.iloc[:1].assign(**{field: value}))
        with self.assertRaises(ValueError):
            predict(self.bundle, self.df.drop(columns='rooms'))

    def test_category_codes_do_not_depend_on_inference_batch(self):
        one = predict(self.bundle, self.df.iloc[:1])['referencia_publicacion_usd_m2'].iloc[0]
        all_rows = predict(self.bundle, self.df)['referencia_publicacion_usd_m2'].iloc[0]
        self.assertAlmostEqual(one, all_rows)

    def test_clean_pipeline_uses_saved_model_and_preserves_ids(self):
        clean = self.df.rename(columns={'neighborhood': 'barrio', 'rooms': 'ambientes',
                                       'covered_area': 'superficie_cubierta_m2', 'agency': 'fuente'})
        with tempfile.TemporaryDirectory() as tmp:
            save(self.bundle, self.report, Path(tmp))
            with published(Path(tmp)):
                result, skipped = predict_clean(clean, load())
        self.assertEqual(skipped, 0)
        self.assertEqual(result['id'].tolist(), self.df['id'].tolist())
        self.assertTrue(result['modelo_version'].eq(self.bundle['version']).all())
