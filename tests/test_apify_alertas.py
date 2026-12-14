"""Archivos que se suben al Actor de alertas, sin red."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from precio_entorno import apify_alertas


class SourceFilesTests(unittest.TestCase):
    def test_uploads_exactly_the_modules_the_dockerfile_copies(self):
        names = [f['name'] for f in apify_alertas.source_files()]
        self.assertIn('precio_entorno/actor_main.py', names)
        self.assertIn('precio_entorno/actor_alertas.py', names)
        self.assertIn('.actor/Dockerfile', names)
        self.assertEqual(len(names), len(set(names)))
        # Nada de datos, secretos ni módulos de entrenamiento.
        for name in names:
            self.assertFalse(name.startswith('data/') or name.endswith('.env') or 'modelo' in name, name)

    def test_the_uploaded_modules_import_alone(self):
        """La imagen solo tiene lo que copia el Dockerfile. El 8/12/2026 el build 0.1.6 falló al arrancar porque
        `importing` pasó a importar `contrato` y el Dockerfile no lo copiaba; las pruebas usaban el repositorio
        entero y no lo vieron."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            for item in apify_alertas.source_files():
                path = target / item['name']
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(item['content'], encoding='utf-8')
            # `actor_main` importa el SDK de Apify, que no es dependencia del producto: se prueba su núcleo.
            code = 'import precio_entorno.actor_alertas; print("ok")'
            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
            done = subprocess.run([sys.executable, '-E', '-c', code], cwd=target, env=env,
                                  capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        self.assertEqual(done.stdout.strip(), 'ok')

    def test_shared_dependencies_have_the_same_version_in_the_image_and_the_product(self):
        """El Actor corre el mismo código que el producto: si una dependencia está en los dos archivos, misma versión."""
        def pins(path):
            found = {}
            for line in path.read_text(encoding='utf-8').splitlines():
                spec = line.split('#')[0].split(';')[0].strip()  # Sin comentario ni marcador de entorno.
                if '==' in spec:
                    name, version = spec.split('==')
                    found[name.split('[')[0].strip().lower()] = version.strip()
            return found
        root = Path(apify_alertas.ROOT)
        actor, product = pins(root / '.actor/requirements.txt'), pins(root / 'requirements.txt')
        self.assertIn('scrapling', set(actor) & set(product))
        self.assertEqual({n: actor[n] for n in set(actor) & set(product)},
                         {n: product[n] for n in set(actor) & set(product)})

    def test_the_image_carries_no_network_client_for_make(self):
        """El Actor devuelve las alertas en su dataset y Make las lee: no necesita el cliente HTTP de Make."""
        self.assertNotIn('precio_entorno/make_webhook.py', apify_alertas.modules())


class WebhookTests(unittest.TestCase):
    """El webhook que avisa a Make el fin de cada corrida (Make lanza el Actor sin esperarlo)."""

    class FakeApify:
        def __init__(self, existing):
            self.existing, self.calls = existing, []

        def json(self, method, path, params=None, body=None):
            self.calls.append((method, path, body))
            if method == 'GET':
                return {'items': self.existing}
            return {'id': 'w-nuevo' if method == 'POST' else path.split('/')[-1]}

    def test_the_payload_carries_the_key_the_run_and_valid_json(self):
        import json
        spec = apify_alertas.webhook_spec('https://ficticio.invalid/hook', 'k1')
        self.assertEqual(spec['condition'], {'actorId': apify_alertas.ACTOR_ID})
        self.assertIn('ACTOR.RUN.FAILED', spec['eventTypes'])  # una corrida que falla también avisa al equipo
        body = spec['payloadTemplate'].replace('{{eventType}}', '"ACTOR.RUN.SUCCEEDED"').replace(
            '{{resource}}', '{"id": "r1"}')
        self.assertEqual(json.loads(body), {'tipo': 'corrida', 'clave': 'k1', 'evento': 'ACTOR.RUN.SUCCEEDED',
                                            'run': {'id': 'r1'}})

    def test_creates_the_webhook_once_and_then_updates_it(self):
        api = self.FakeApify([{'id': 'otro', 'description': 'de otra integración'}])
        self.assertEqual(apify_alertas.ensure_webhook(api, 'https://ficticio.invalid/hook', 'k1'), 'w-nuevo')
        self.assertEqual([c[:2] for c in api.calls], [('GET', f'acts/{apify_alertas.ACTOR_ID}/webhooks'),
                                                      ('POST', 'webhooks')])
        api = self.FakeApify([{'id': 'w1', 'description': apify_alertas.WEBHOOK_DESCRIPTION}])
        self.assertEqual(apify_alertas.ensure_webhook(api, 'https://ficticio.invalid/hook', 'k2'), 'w1')
        method, path, body = api.calls[-1]
        self.assertEqual((method, path), ('PUT', 'webhooks/w1'))
        self.assertIn('"clave": "k2"', body['payloadTemplate'])


if __name__ == '__main__':
    unittest.main()


class CapacityTests(unittest.TestCase):
    def test_last_searches_reads_the_summary_of_the_last_good_run(self):
        class FakeApify:
            def __init__(self, runs):
                self.runs, self.calls = runs, []

            def json(self, method, path, params=None):
                self.calls.append((path, params))
                return {'items': self.runs}

            def call(self, method, path):
                self.calls.append((path, None))
                return b'{"estado": "ok", "busquedas": 2, "alertas": 0}', 'application/json'

        api = FakeApify([{'defaultKeyValueStoreId': 'kv1'}])
        self.assertEqual(apify_alertas.last_searches(api), 2)
        self.assertEqual(api.calls[0][1]['status'], 'SUCCEEDED')
        self.assertEqual(api.calls[1][0], 'key-value-stores/kv1/records/OUTPUT')
        self.assertIsNone(apify_alertas.last_searches(FakeApify([])))

    def test_token_prefers_the_secret_and_survives_without_env_file(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {'APIFY_ALERTAS_TOKEN': 'secreto'}):
            self.assertEqual(apify_alertas.token(), 'secreto')
        with patch.object(apify_alertas, 'variable', return_value=None), \
                patch.object(apify_alertas, 'apify_token', side_effect=ValueError('sin .env')):
            self.assertIsNone(apify_alertas.token())
