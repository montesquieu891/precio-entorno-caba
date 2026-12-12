"""Actor de Analytics: una carpeta cerrada que solo orquesta, lee por el SDK y carga un modelo ya hecho.

Las pruebas de empaquetado son el control propio de los criterios de la devolución técnica (C1 a C5):
el main solo orquesta, el dato entra y sale por el SDK, no hay entrenamiento y el modelo se carga
desde una ruta anclada a la carpeta del Actor. Todos los avisos son ficticios.
"""

import ast
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
import unittest
from pathlib import Path
from unittest import mock

import joblib
import pandas as pd

from actores.analytics.src import entrada, inferencia, limpieza, negocio
from actores.analytics.src.entrada import model_frame
from precio_entorno import apify_analytics

ROOT = Path(__file__).resolve().parents[1]
ACTOR = ROOT / 'actores/analytics'
SHARED = ('precio_entorno/__init__.py', 'precio_entorno/contrato.py')
THIRD_PARTY = {'apify', 'joblib', 'numpy', 'pandas', 'sklearn'}
LOOPS = (ast.For, ast.AsyncFor, ast.While)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def actor_files():
    """Código que corre en el Actor: main.py, src/ y el contrato de avisos que comparte con Lüga."""
    return [ACTOR / 'main.py', *sorted((ACTOR / 'src').glob('*.py')), *[ROOT / f for f in SHARED]]


def top_modules(path):
    """Módulos de primer nivel que importa un archivo (sin los relativos)."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    found = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    found |= {n.module.split('.')[0] for n in ast.walk(tree)
              if isinstance(n, ast.ImportFrom) and n.module and not n.level}
    return found


def loop_depth(node, depth=0):
    """Niveles de bucle, contando cada `for` de una comprensión como un nivel (como el análisis de la docente)."""
    deepest = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        inner = depth + (1 if isinstance(child, LOOPS) else len(child.generators) if isinstance(child, COMPREHENSIONS) else 0)
        deepest = max(deepest, loop_depth(child, inner))
    return deepest


def logic_statements(tree):
    """Sentencias de lógica: todo menos docstrings, imports y la guarda `if __name__ == '__main__'`."""
    count = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt) or isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        count += 1
    return count


def published(folder):
    """Hace de cuenta que el modelo de `folder` es el publicado en la carpeta del Actor."""
    return mock.patch.multiple(inferencia, MODELO=folder / 'modelo.joblib', EVALUACION=folder / 'evaluacion.json')


class FakeModel:
    def predict(self, x):
        return x['covered_area'].to_numpy() * 0 + 2000.0


def bundle(numeric=('covered_area', 'rooms', 'dist_parque_m')):
    return {'model': FakeModel(), 'numeric': list(numeric), 'categorical': ['neighborhood'],
            'barrios': ['Caballito', 'Almagro'], 'version': 'ficticio',
            'report': {'modelo_prueba': {'mae': 400.0}, 'baseline_prueba': {'mae': 600.0},
                       'prueba_solo_campos_importador': {'mae': 580.0}}}


def clean():
    return pd.DataFrame([
        {'id': 'a:1', 'barrio': 'Caballito', 'ambientes': 2, 'superficie_cubierta_m2': 50, 'precio': 75000,
         'moneda': 'USD', 'precio_m2_usd': 1500.0, 'url': 'https://example.invalid/1'},   # 25 % debajo.
        {'id': 'a:2', 'barrio': 'Caballito', 'ambientes': 2, 'superficie_cubierta_m2': 50, 'precio': 105000,
         'moneda': 'USD', 'precio_m2_usd': 2100.0, 'url': 'https://example.invalid/2'},   # 5 % encima: cerca.
        {'id': 'a:3', 'barrio': 'Almagro', 'ambientes': 3, 'superficie_cubierta_m2': 40, 'precio': 100000,
         'moneda': 'USD', 'precio_m2_usd': 2500.0, 'url': 'https://example.invalid/3'},   # 25 % encima.
        {'id': 'a:4', 'barrio': 'Palermo', 'ambientes': 1, 'superficie_cubierta_m2': 30, 'precio': 60000,
         'moneda': 'USD', 'precio_m2_usd': 2000.0, 'url': 'https://example.invalid/4'},   # Barrio no visto.
        {'id': 'a:5', 'barrio': 'Almagro', 'ambientes': 2, 'superficie_cubierta_m2': 45, 'precio': 90000000,
         'moneda': 'ARS', 'precio_m2_usd': None, 'url': 'https://example.invalid/5'},     # Fuera: moneda.
    ])


class InferenceAndBusinessTests(unittest.TestCase):
    def test_reads_each_listing_against_its_reference(self):
        data = clean()
        predictions, skipped = inferencia.predict_clean(data, bundle())
        self.assertEqual(skipped, 1)
        ordered = negocio.compare_with_reference(data, predictions)
        self.assertEqual(ordered['lectura'].tolist(), ['debajo de la referencia', 'cerca de la referencia',
                                                       'encima de la referencia', 'sin lectura'])
        table = ordered.set_index('id')
        self.assertEqual(table.at['a:1', 'lectura'], 'debajo de la referencia')
        self.assertEqual(table.at['a:1', 'diferencia_pct'], -25.0)
        self.assertEqual(table.at['a:2', 'lectura'], 'cerca de la referencia')
        self.assertEqual(table.at['a:3', 'lectura'], 'encima de la referencia')
        self.assertEqual(table.at['a:4', 'lectura'], 'sin lectura')
        self.assertEqual(table.at['a:1', 'referencia_publicacion_usd'], 100000)
        self.assertNotIn('a:5', table.index)
        self.assertEqual(negocio.to_review(ordered)['id'].tolist(), ['a:1'])

    def test_summary_counts_and_uses_basic_error_without_enrichment(self):
        data = clean()
        predictions, skipped = inferencia.predict_clean(data, bundle())
        table = negocio.compare_with_reference(data, predictions)
        summary = negocio.summary(table, bundle(), skipped)
        self.assertEqual((summary['debajo'], summary['cerca'], summary['encima'], summary['sin_lectura']),
                         (1, 1, 1, 1))
        self.assertEqual(summary['fuera_por_moneda'], 1)
        self.assertEqual(summary['pct_a_revisar_primero'], 25.0)
        self.assertTrue(summary['solo_campos_basicos'])          # dist_parque_m no vino en el CSV.
        self.assertEqual(summary['mae_aplicable_usd_m2'], 580.0)
        enriched = negocio.summary(table.assign(variables_numericas_faltantes=0), bundle(), skipped)
        self.assertFalse(enriched['solo_campos_basicos'])
        self.assertEqual(enriched['mae_aplicable_usd_m2'], 400.0)

    def test_predictions_body_is_plain_json(self):
        data = clean()
        table = negocio.compare_with_reference(data, inferencia.predict_clean(data, bundle())[0])
        body = negocio.predictions_body(table)
        self.assertEqual(body['data'][0]['range'], 'predicciones!A1')
        self.assertEqual(len(body['data'][0]['values']), 5)
        self.assertNotIn('NaN', json.dumps(body))

    def test_model_does_not_see_dashboard_imputations(self):
        data = clean().assign(latitud=-34.61, longitud=-58.43, superficie_total_m2=60.0,
                              ubicacion_origen=['publicada', 'mediana_barrio', 'publicada', 'mediana_comuna', 'publicada'],
                              superficie_total_imputada=['False', 'True', 'False', 'False', 'True'])
        frame, _ = model_frame(data)
        rows = frame.set_index('id')
        self.assertEqual(rows.at['a:1', 'latitude'], -34.61)
        self.assertTrue(pd.isna(rows.at['a:2', 'latitude']) and pd.isna(rows.at['a:2', 'longitude']))
        self.assertTrue(pd.isna(rows.at['a:4', 'latitude']))
        self.assertTrue(pd.isna(rows.at['a:2', 'total_area_m2']))
        self.assertEqual(rows.at['a:3', 'total_area_m2'], 60.0)

    def test_rejects_batch_without_usd_listings(self):
        with self.assertRaisesRegex(ValueError, 'USD'):
            inferencia.predict_clean(clean().assign(moneda='ARS'), bundle())

    def test_check_rejects_other_artifact_or_sklearn_version(self):
        import sklearn
        buffer = io.BytesIO()
        joblib.dump({'numeric': [], 'version': 'x'}, buffer)
        data = buffer.getvalue()
        report = {'artefacto_sha256': hashlib.sha256(data).hexdigest(), 'sklearn': sklearn.__version__}
        inferencia.check(data, report)
        with self.assertRaisesRegex(ValueError, 'huella'):
            inferencia.check(data + b'alterado', report)
        with self.assertRaisesRegex(ValueError, 'scikit-learn'):
            inferencia.check(data, {**report, 'sklearn': '0.0'})


# El modelo publicado no está en el repositorio público (lleva datos de avisos): estas pruebas corren donde
# se empaquetó, y en la CI se saltean.
needs_published_model = unittest.skipUnless(inferencia.MODELO.exists(),
                                            'modelo.joblib no está en el repositorio público: vive en disco y en Apify')


class ActorPackagingTests(unittest.TestCase):
    def test_actor_folder_is_closed_and_has_no_training(self):
        # El Actor importa solo su src/, la biblioteca estándar, sus dependencias y el contrato de avisos.
        import sys
        for path in actor_files():
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                text = path.read_text(encoding='utf-8')
                outside = top_modules(path) - set(sys.stdlib_module_names) - THIRD_PARTY - {'src', 'precio_entorno'}
                self.assertEqual(outside, set())
                self.assertFalse(re.search(r'GridSearchCV|GroupKFold|\.fit\(|partial_fit|import pickle', text))
        shared = {n.module for f in actor_files() for n in ast.walk(ast.parse(f.read_text(encoding='utf-8')))
                  if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith('precio_entorno')}
        self.assertEqual(shared, {'precio_entorno.contrato'})   # Y el contrato no importa nada del paquete.

    def test_main_only_orchestrates(self):
        # C1: ≤30 sentencias de lógica, ≤3 funciones, un nivel de bucle; solo get_input → etapas → push_data.
        tree = ast.parse((ACTOR / 'main.py').read_text(encoding='utf-8'))
        functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        self.assertLessEqual(logic_statements(tree), 30)
        self.assertLessEqual(len(functions), 3)
        self.assertLessEqual(max(loop_depth(f) for f in functions), 1)
        self.assertEqual(top_modules(ACTOR / 'main.py'), {'asyncio', 'apify', 'src'})
        sdk = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and isinstance(n.func.value, ast.Name) and n.func.value.id == 'Actor'}
        self.assertEqual(sdk, {'get_input', 'open_key_value_store', 'set_value', 'push_data', 'set_status_message'})

    def test_actor_reads_data_only_through_the_sdk(self):
        # C2: ningún archivo del Actor baja datos ni escribe archivos; el dato llega solo en la entrada.
        for path in actor_files():
            text = path.read_text(encoding='utf-8')
            with self.subTest(path=path.name):
                self.assertFalse(re.search(r'urllib\.request|urlopen|import requests|httpx|aiohttp|https?://\w', text))
                self.assertFalse(re.search(r'write_text|write_bytes|to_csv\(\s*[\'"(]|open\(', text))
        schema = json.loads((ACTOR / '.actor/input_schema.json').read_text(encoding='utf-8'))
        self.assertEqual(set(schema['properties']), {'operacion', 'contenidoBase64', 'nombreArchivo'})

    def test_no_function_has_nested_loops(self):
        # C3: ninguna función del Actor con dos niveles de bucle, contando los de las comprensiones.
        for path in actor_files():
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    with self.subTest(function=f'{path.name}:{node.name}'):
                        self.assertLessEqual(loop_depth(node), 1)

    def test_input_is_decoded_from_base64_only(self):
        data = b'id,barrio\n1,Caballito\n'
        encoded = base64.b64encode(data).decode()
        self.assertEqual(entrada.read_input({'operacion': 'eda', 'contenidoBase64': encoded}), ('eda', data, 'avisos.json'))
        wrapped = encoded[:8] + '\n' + encoded[8:]
        self.assertEqual(entrada.read_input({'operacion': 'eda', 'contenidoBase64': wrapped})[1], data)
        with self.assertRaisesRegex(ValueError, 'contenidoBase64'):
            entrada.read_input({'operacion': 'eda', 'contenidoUrl': 'https://example.invalid/a.csv'})
        with self.assertRaisesRegex(ValueError, 'base64'):
            entrada.read_input({'operacion': 'eda', 'contenidoBase64': 'no es base64!'})
        with self.assertRaisesRegex(ValueError, 'operacion'):
            entrada.read_input({'operacion': 'entrenar', 'contenidoBase64': encoded})

    @needs_published_model
    def test_model_path_is_anchored_published_and_checked(self):
        # C5: ruta anclada a la carpeta del Actor, el archivo existe, se verifica y falla explícito si falta.
        self.assertEqual(inferencia.MODELO, Path(inferencia.__file__).resolve().parent / 'modelo' / 'modelo.joblib')
        self.assertEqual(inferencia.MODELO.suffix, '.joblib')
        self.assertTrue(inferencia.MODELO.exists() and inferencia.EVALUACION.exists())
        bundle = inferencia.load()
        self.assertEqual(bundle['version'], json.loads(inferencia.EVALUACION.read_text(encoding='utf-8'))['version'])
        with tempfile.TemporaryDirectory() as tmp:
            with published(Path(tmp)), self.assertRaisesRegex(FileNotFoundError, 'apify_analytics empaquetar'):
                inferencia.load()

    def test_package_publishes_checked_artifacts_in_the_actor_folder(self):
        import sklearn
        with tempfile.TemporaryDirectory() as tmp:
            folder, actor = Path(tmp) / 'entrenado', Path(tmp) / 'actor'
            folder.mkdir()
            buffer = io.BytesIO()
            joblib.dump({'numeric': [], 'version': 'x'}, buffer)
            (folder / 'modelo.joblib').write_bytes(buffer.getvalue())
            report = {'artefacto_sha256': hashlib.sha256(buffer.getvalue()).hexdigest(), 'sklearn': sklearn.__version__}
            (folder / 'evaluacion.json').write_text(json.dumps(report), encoding='utf-8')
            summary = {'barrios': [], 'calidad': {'sha256': limpieza.CRIMES_SHA256, 'periodo': ['a', 'b']}}
            targets = published(actor / 'modelo')
            crimes = mock.patch.object(inferencia, 'DELITOS', actor / 'referencias' / 'delitos_barrio.json')
            with targets, crimes, mock.patch('precio_entorno.eda_delitos.barrio_summary', return_value=summary):
                written = apify_analytics.package(folder, folder / 'delitos.csv')
                self.assertEqual(inferencia.load()['version'], 'x')   # Lo publicado se carga igual que en el Actor.
                self.assertEqual(inferencia.load()['delitos_barrio'], summary)
            self.assertEqual([p.name for p in written], ['modelo.joblib', 'evaluacion.json', 'delitos_barrio.json'])
            with targets, crimes, mock.patch('precio_entorno.eda_delitos.barrio_summary',
                                             return_value={**summary, 'calidad': {'sha256': 'otro'}}):
                with self.assertRaisesRegex(SystemExit, 'SHA-256'):
                    apify_analytics.package(folder, folder / 'delitos.csv')
            (folder / 'modelo.joblib').write_bytes(buffer.getvalue() + b'alterado')
            with targets, crimes, self.assertRaisesRegex(SystemExit, 'huella'):
                apify_analytics.package(folder, folder / 'delitos.csv')

    @needs_published_model
    def test_uploaded_files_and_dockerfile_match_the_actor_folder(self):
        files = {f['name']: f for f in apify_analytics.source_files()}
        self.assertEqual({n for n in files if n.startswith('precio_entorno/')}, set(SHARED))
        self.assertEqual(files['src/modelo/modelo.joblib']['format'], 'BASE64')
        self.assertIn('main.py', files)
        self.assertIn('src/referencias/delitos_barrio.json', files)
        self.assertFalse([n for n in files if '__pycache__' in n or n.startswith(('entrenamiento', 'data/'))])
        docker = (ACTOR / '.actor/Dockerfile').read_text(encoding='utf-8')
        self.assertIn(f"COPY {' '.join(SHARED)} ./precio_entorno/", docker)
        self.assertIn('COPY main.py ./', docker)
        self.assertIn('COPY src ./src', docker)
        self.assertIn('CMD ["python", "main.py"]', docker)

    def test_record_signature_matches_the_apify_client(self):
        try:
            from apify_client._utils.crypto import create_hmac_signature
        except ImportError:
            self.skipTest('apify-client no está instalado')
        self.assertEqual(apify_analytics.record_signature('secreto', 'codigo-1.zip'),
                         create_hmac_signature('secreto', 'codigo-1.zip'))

    def test_code_too_large_for_inline_files_travels_as_a_zip(self):
        files = apify_analytics.source_files()
        small = [f for f in files if f['format'] == 'TEXT']

        class FakeApi:
            calls = []

            def json(self, method, path, **kw):
                self.calls.append((method, path))
                return {'id': 'almacen', 'urlSigningSecretKey': 'secreto'}

            def call(self, method, path, raw=None, **kw):
                self.calls.append((method, path))
                self.raw = raw

        api = FakeApi()
        self.assertEqual(apify_analytics.source_version(api, small)['sourceType'], 'SOURCE_FILES')
        self.assertEqual(api.calls, [])
        big = [*small, {'name': 'src/modelo/relleno.joblib', 'format': 'BASE64',
                        'content': base64.b64encode(os.urandom(3 * 2**20)).decode()}]
        version = apify_analytics.source_version(api, big)
        self.assertEqual(version['sourceType'], 'TARBALL')
        self.assertIn('/key-value-stores/almacen/records/codigo-', version['tarballUrl'])
        self.assertRegex(version['tarballUrl'], r'\?signature=[0-9A-Za-z]+$')
        with zipfile.ZipFile(io.BytesIO(api.raw)) as archive:
            self.assertEqual(set(archive.namelist()), {f['name'] for f in big})

    @needs_published_model
    def test_delivery_export_is_the_uploaded_actor_and_runs_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            apify_analytics.export(target)
            names = {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
            self.assertEqual(names, {f['name'] for f in apify_analytics.source_files()} | {'.gitignore'})
            self.assertIn('README.md', names)
            self.assertEqual((target / 'src/modelo/modelo.joblib').read_bytes(), inferencia.MODELO.read_bytes())
            # La carpeta exportada se importa sola, sin el resto del repositorio en la ruta.
            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
            code = 'from src import etapas, inferencia; print(sorted(etapas.STAGES), inferencia.MODELO.exists())'
            done = subprocess.run([sys.executable, '-c', code], cwd=target, env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout.strip(), "['eda', 'etl', 'inferencia'] True")

    def test_alerts_dockerfile_copies_no_training(self):
        lines = (ROOT / '.actor/Dockerfile').read_text(encoding='utf-8').replace('\\\n', ' ').splitlines()
        copied = ' '.join(line for line in lines if line.startswith('COPY '))
        self.assertNotIn('entrenamiento', copied)
        self.assertNotIn('actores/analytics', copied)


class StageTests(unittest.TestCase):
    def test_inference_stage_publishes_review_list_and_full_table(self):
        content = entrada.csv_text(clean()).encode()
        with mock.patch.object(inferencia, 'load', return_value=bundle()):
            from actores.analytics.src import etapas
            result = etapas.run('inferencia', content, 'limpio.csv')
        self.assertEqual(set(result['registros']), {'predicciones.csv', 'RESUMEN_INFERENCIA', 'OUTPUT'})
        self.assertEqual([r['id'] for r in result['dataset']], ['a:1'])
        self.assertEqual(result['pipeline'], {})
        self.assertIn('para revisar primero', result['estado'])


if __name__ == '__main__':
    unittest.main()
