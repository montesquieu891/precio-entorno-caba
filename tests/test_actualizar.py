"""Pruebas de la actualización periódica con sitios ficticios."""

import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from actores.analytics.src import inferencia
from precio_entorno import actualizar, inmobiliarias, make_webhook
from datetime import datetime, timezone

from precio_entorno.actualizar import sweep_due, update
from precio_entorno.inmobiliarias import CATALOG, PoliteClient, record, scrape_migliorisi
from precio_entorno.store import Store, freshness


def fake_site(ids):
    def scrape(client, captured_at, max_listings, known=frozenset()):
        return [record('ficticia', i, f'https://example.invalid/{i}', captured_at, price=100000, currency='USD',
                       covered_area_m2=45, rooms=2, neighborhood='Caballito') for i in ids], Counter()
    return scrape


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.store = Store(self.dir / 'real.sqlite3')
        self.store.save_search('Caballito', 110000, 40, 2)
        self.client = PoliteClient(fetch=lambda url, params=None: (200, ''), pause_s=0, sleep=lambda s: None)

    def run_update(self, name, ids):
        with patch.dict(inmobiliarias.SITES, {'ficticia': fake_site(ids)}, clear=True):
            return update(self.store, self.dir / name, ['ficticia'], 10, client=self.client,
                          history=self.dir / 'actualizaciones.jsonl', echo=lambda line: None)

    def test_new_ids_generate_one_alert_each_and_repeats_none(self):
        first = self.run_update('c1', ['1', '2'])
        self.assertEqual((first['nuevos'], first['alertas_nuevas']), (2, 2))
        second = self.run_update('c2', ['2', '3'])
        self.assertEqual((second['nuevos'], second['repetidos'], second['alertas_nuevas']), (1, 1, 1))
        self.assertEqual([a['aviso'] for a in second['alertas']], ['ficticia:3'])
        history = [json.loads(line) for line in (self.dir / 'actualizaciones.jsonl').read_text().splitlines()]
        self.assertEqual([h['alertas_nuevas'] for h in history], [2, 1])
        self.assertTrue(all(i['source'] == CATALOG for i in
                            json.loads((self.dir / 'c2' / 'avisos.json').read_text(encoding='utf-8'))))

    def test_migliorisi_skips_details_of_known_listings(self):
        listing_page = ('<a href="/propiedad/ver/a1/x"> <div> <img title="DEPARTAMENTO. 2 ambientes. VENTA. '
                        'Almagro. CALLE"> </div></a><a href="/propiedad/ver/a2/y"> <div> <img title="DEPARTAMENTO.'
                        ' 2 ambientes. VENTA. Almagro. CALLE"> </div></a>')
        detail = '<p>Precio U$S 100.000</p><td>Superficie Cubierta</td><td>45 m2</td>'
        calls = []

        def fetch(url, params=None):
            calls.append(url)
            return 200, listing_page if 'busqueda' in url else ('' if 'robots' in url else detail)
        client = PoliteClient(fetch=fetch, pause_s=0, sleep=lambda s: None)
        listings, skipped = scrape_migliorisi(client, '2026-11-09', 10, known=frozenset({'migliorisi:a1'}))
        self.assertEqual([l['listing_id'] for l in listings], ['migliorisi:a2'])
        self.assertEqual(skipped['ya_conocido'], 1)
        self.assertFalse(any('/propiedad/ver/a1/' in c for c in calls))
        # Las conocidas ocupan la ventana de recientes: con tope 1, no se baja a la ficha siguiente.
        window, skipped = scrape_migliorisi(client, '2026-11-09', 1, known=frozenset({'migliorisi:a1'}))
        self.assertEqual((window, skipped['ya_conocido']), ([], 1))

    def test_inference_failure_does_not_undo_import_or_alerts(self):
        with patch.dict(inmobiliarias.SITES, {'ficticia': fake_site(['1'])}, clear=True):
            with patch.object(inferencia, 'MODELO', self.dir / 'ausente' / 'modelo.joblib'):
                result = update(self.store, self.dir / 'con-modelo', ['ficticia'], 10,
                                client=self.client, echo=lambda line: None, infer=True)
        self.assertEqual(result['inferencia']['estado'], 'error')
        self.assertNotEqual(result['estado'], 'error')
        self.assertEqual(result['alertas_nuevas'], 1)
        self.assertEqual(len(self.store.listings()), 1)


class FailureCharacterizationTests(unittest.TestCase):
    """Caracterización: cómo termina hoy una corrida que falla, y qué recibe Make."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.store = Store(self.dir / 'real.sqlite3')
        self.sent = []

    def post(self, url, body):
        self.sent.append(body)
        return 200

    def test_a_capture_failure_is_returned_logged_and_sent_to_make(self):
        def broken(client, captured_at, max_listings, known=frozenset()):
            raise OSError('sin conexión')
        with patch.dict(inmobiliarias.SITES, {'ficticia': broken}, clear=True):
            entry = update(self.store, self.dir / 'c1', ['ficticia'], 10, client=PoliteClient(),
                           history=self.dir / 'h.jsonl', echo=lambda line: None,
                           webhook='https://ficticio.make.com/marcador', post=self.post)
        self.assertEqual((entry['estado'], entry['alertas']), ('error', []))
        self.assertEqual(entry['error'], 'OSError: sin conexión')
        self.assertEqual(entry['make'], {'enviado': True, 'http': 200, 'intentos': 1})
        self.assertEqual((self.sent[0]['estado'], self.sent[0]['error'], self.sent[0]['cantidad']),
                         ('error', 'OSError: sin conexión', 0))
        logged = json.loads((self.dir / 'h.jsonl').read_text(encoding='utf-8'))
        self.assertEqual((logged['estado'], logged['make']['enviado']), ('error', True))

    def test_inference_on_rentals_without_a_rent_model_is_an_error_not_a_failed_run(self):
        from precio_entorno import valuaciones
        with patch.object(actualizar, '_capture_and_import', return_value={'estado': 'ok', 'alertas': []}), \
                patch.object(valuaciones, 'RENT_MODEL', self.dir / 'sin-modelo'):
            entry = update(self.store, self.dir / 'c1', ['ficticia'], 10, client=PoliteClient(),
                           echo=lambda line: None, operation='alquiler', infer=True)
        self.assertEqual(entry['estado'], 'ok')
        self.assertEqual(entry['inferencia']['estado'], 'error')
        self.assertIn('Todavía no hay modelo de alquiler', entry['inferencia']['error'])

    def test_make_test_runs_are_fictitious_and_cover_each_route(self):
        error, searches = actualizar.test_run('error', 'venta')
        self.assertEqual((error['estado'], searches), ('error', []))
        self.assertFalse(set(make_webhook.COUNTS) & set(error))
        alerts, searches = actualizar.test_run('alertas', 'alquiler')
        self.assertEqual([a['aviso'] for a in alerts['alertas']], ['prueba:ficticio-1', 'prueba:ficticio-2'])
        self.assertEqual((searches[0]['currency'], alerts['alertas'][0]['moneda']), ('ARS', 'ARS'))
        quiet, _ = actualizar.test_run('sin-novedades', 'venta')
        self.assertEqual((quiet['estado'], quiet['alertas']), ('ok', []))

    def test_command_line_refuses_to_capture_without_confirmed_authorization(self):
        with patch.object(sys, 'argv', ['actualizar']), patch.object(make_webhook, 'webhook_url', return_value=None):
            with self.assertRaises(SystemExit) as stop, patch('sys.stderr'):
                actualizar.main()
        self.assertEqual(stop.exception.code, 1)

    def test_command_line_make_test_needs_a_webhook(self):
        with patch.object(sys, 'argv', ['actualizar', '--probar-make']), \
                patch.object(make_webhook, 'webhook_url', return_value=None):
            with self.assertRaises(SystemExit) as stop, patch('sys.stderr'):
                actualizar.main()
        self.assertEqual(stop.exception.code, 1)


class FreshnessTests(unittest.TestCase):
    def test_hides_listings_not_seen_in_the_days_before_the_last_capture(self):
        rows = [{'id': 'a', 'last_seen': '2026-12-07T12:00:00+00:00'},
                {'id': 'b', 'last_seen': '2026-11-16T12:00:00+00:00'},  # justo 21 días antes: se muestra
                {'id': 'c', 'last_seen': '2026-11-15T11:59:59+00:00'},
                {'id': 'd', 'last_seen': None}]
        result = freshness(rows)
        self.assertEqual([i['id'] for i in result['avisos']], ['a', 'b', 'd'])
        self.assertEqual((result['ocultos'], result['dias'], result['referencia']),
                         (1, 21, '2026-12-07T12:00:00+00:00'))

    def test_counts_from_the_last_capture_not_from_today(self):
        rows = [{'id': 'a', 'last_seen': '2020-01-30T00:00:00'}, {'id': 'b', 'last_seen': '2020-01-20T00:00:00'}]
        self.assertEqual(freshness(rows)['ocultos'], 0)
        self.assertEqual(freshness([])['ocultos'], 0)


class SweepScheduleTests(unittest.TestCase):
    NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)

    def history(self, *entries):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / 'actualizaciones.jsonl'
        lines = [json.dumps(e) for e in entries] + ['no es json']
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return path

    def test_sweeps_when_none_was_requested_in_the_last_days(self):
        self.assertTrue(sweep_due(None, 'venta', 7, self.NOW))
        recent = {'operacion': 'venta', 'fecha': '2026-12-03T12:00:02+00:00', 'estado': 'parcial',
                  'barrido_pedido': True}
        self.assertFalse(sweep_due(self.history(recent), 'venta', 7, self.NOW))
        self.assertTrue(sweep_due(self.history(recent), 'alquiler', 7, self.NOW))
        self.assertTrue(sweep_due(self.history({**recent, 'fecha': '2026-11-29T12:00:00+00:00'}), 'venta', 7, self.NOW))
        self.assertTrue(sweep_due(self.history({**recent, 'estado': 'error'}), 'venta', 7, self.NOW))
        self.assertTrue(sweep_due(self.history({**recent, 'barrido_pedido': False}), 'venta', 7, self.NOW))

    def test_run_records_the_sweep_and_the_share_of_stale_listings(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        store = Store(root / 'real.sqlite3')
        client = PoliteClient(fetch=lambda url, params=None: (200, ''), pause_s=0, sleep=lambda s: None)
        with patch.dict(inmobiliarias.SITES, {'ficticia': fake_site(['1', '2'])}, clear=True):
            entry = update(store, root / 'c1', ['ficticia'], 10, client=client, history=root / 'h.jsonl',
                           echo=lambda line: None, full_sweep=True)
        self.assertTrue(entry['barrido_pedido'])
        self.assertEqual(entry['frescura'], {'vigentes': 2, 'sin_ver': 0, 'dias': 21, 'porcentaje_sin_ver': 0.0})
