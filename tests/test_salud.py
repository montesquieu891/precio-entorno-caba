"""Chequeo de salud: corridas que faltan, sitios detenidos, escenarios de Make apagados y cuándo se avisa."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from precio_entorno import salud
from precio_entorno import make_escenarios
from precio_entorno.make_escenarios import NAMES

from ficticios import WEBHOOK_MAKE

NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)


def run(operation, days_ago, estado='ok', sitios=None, **extra):
    return {'operacion': operation, 'fecha': (NOW - timedelta(days=days_ago)).isoformat(), 'estado': estado,
            'sitios': sitios or {'century21': 'completo'}, '_cuando': NOW - timedelta(days=days_ago), **extra}


class ModelCycleTests(unittest.TestCase):
    def check(self, entry, published_version='v1'):
        with tempfile.TemporaryDirectory() as tmp:
            cycle, published = Path(tmp) / 'ciclo.json', Path(tmp) / 'evaluacion.json'
            if entry is not None:
                cycle.write_text(json.dumps(entry), encoding='utf-8')
            published.write_text(json.dumps({'version': published_version}), encoding='utf-8')
            return salud.check_model(cycle, published)

    def test_no_cycle_or_quiet_cycle_has_no_problems(self):
        self.assertEqual(self.check(None), [])
        self.assertEqual(self.check({'estado': 'rechazado', 'campeon': 'v1',
                                     'comparacion': {'deriva': {'sesgo_mediano_campeon': -40}}}), [])

    def test_failed_cycle_pending_candidate_and_biased_model(self):
        self.assertIn('falló', self.check({'estado': 'error', 'error': 'sin avisos'})[0])
        self.assertIn('candidato (v2)', self.check({'estado': 'candidato', 'candidato': 'v2'})[0])
        self.assertEqual(self.check({'estado': 'candidato', 'candidato': 'v2'}, published_version='v2'), [])
        biased = {'estado': 'rechazado', 'campeon': 'v1', 'comparacion': {'deriva': {'sesgo_mediano_campeon': -186}}}
        self.assertIn('-186 USD/m²', self.check(biased)[0])


class RunsTests(unittest.TestCase):
    def test_healthy_history_has_no_problems(self):
        entries = [run('venta', 1, frescura={'porcentaje_sin_ver': 42.4, 'dias': 21}), run('alquiler', 1)]
        self.assertEqual(salud.check_runs(entries, NOW), [])

    def test_missing_failed_and_stale_runs(self):
        entries = [run('venta', 5), run('venta', 0.5, 'error', error='OSError: disco lleno'),
                   run('alquiler', 1, frescura={'porcentaje_sin_ver': 61.0, 'dias': 21})]
        problems = salud.check_runs(entries, NOW)
        self.assertIn('La captura de venta no termina bien desde el 02/12', problems[0])
        self.assertIn('falló: OSError: disco lleno', problems[1])
        self.assertIn('61.0 % de los avisos vigentes', problems[2])
        self.assertEqual(len(problems), 3)
        self.assertEqual(salud.check_runs([], NOW, ('venta',)), ['No hay ninguna corrida de venta en el historial.'])

    def test_a_site_stopped_in_consecutive_runs(self):
        blocked = {'century21': 'completo', 'remax': 'detenido: respondió HTTP 403 o un desafío'}
        once = [run('venta', 3, sitios={'century21': 'completo', 'remax': 'completo'}), run('venta', 1, sitios=blocked)]
        self.assertEqual(salud.check_runs(once, NOW, ('venta',)), [])
        twice = [run('venta', 3, sitios=blocked), run('venta', 1, sitios=blocked)]
        self.assertEqual(salud.check_runs(twice, NOW, ('venta',)),
                         ['remax lleva 2 o más corridas de venta sin completarse (detenido).'])

    def test_history_file_skips_broken_lines(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'h.jsonl'
            path.write_text(json.dumps({'operacion': 'venta', 'fecha': '2026-12-06T12:00:00+00:00', 'estado': 'ok'})
                            + '\nroto\n', encoding='utf-8')
            self.assertEqual(len(salud.read_history(path)), 1)
            self.assertEqual(salud.read_history(Path(temp) / 'no-existe.jsonl'), [])


class MakeTests(unittest.TestCase):
    def test_inactive_or_invalid_scenarios(self):
        scenarios = {NAMES['busquedas']: {'isActive': True, 'isinvalid': False},
                     NAMES['alertas']: {'isActive': False, 'isinvalid': True}}
        problems = salud.check_make(scenarios)
        self.assertEqual(len(problems), 1)
        self.assertIn('quedó inválido', problems[0])
        self.assertIn('está apagado', salud.check_make({**scenarios, NAMES['alertas']: {'isActive': False}})[0])
        self.assertEqual(len(salud.check_make({})), 2)

    def test_alert_runs_need_a_success_within_72_hours(self):
        # Registro como lo devuelve Make: ejecuciones (status 1 bien, 3 error) mezcladas con cambios sin estado.
        now = datetime(2026, 12, 10, 18, 0, tzinfo=timezone.utc)
        logs = [{'eventType': 'EXECUTION_END', 'status': 3, 'timestamp': '2026-12-10T17:58:30.000Z'},
                {'eventType': 'MODIFY', 'timestamp': '2026-12-09T12:00:00.000Z'},
                {'eventType': 'EXECUTION_END', 'status': 1, 'timestamp': '2026-12-08T18:15:08.730Z'}]
        self.assertEqual(salud.check_alert_runs(logs, now), [])
        late = salud.check_alert_runs(logs, now + timedelta(hours=25))
        self.assertEqual(len(late), 1)
        self.assertIn('no termina bien desde el 08/12 18:15 UTC', late[0])
        # El caso D1: solo errores de token, ninguna corrida buena en el registro.
        only_errors = [{'eventType': 'EXECUTION_END', 'status': 3, 'timestamp': '2026-12-07T16:11:23.739Z'}]
        self.assertIn('en las últimas 1 entradas', salud.check_alert_runs(only_errors, now)[0])

    def test_capacity_warns_at_80_percent_of_each_limit(self):
        # Créditos de Make en 30 días: 94 el 9/12/2026; el plan Free da 1.000.
        self.assertEqual(salud.check_credits(94), [])
        self.assertEqual(salud.check_credits(799.99), [])
        self.assertIn('800 de los 1000 créditos', salud.check_credits(800)[0])
        # Búsquedas activas: Make y el Actor leen hasta 200.
        self.assertEqual(salud.check_searches(None), [])
        self.assertEqual(salud.check_searches(159), [])
        self.assertIn('Hay 160 búsquedas activas', salud.check_searches(160)[0])

    def test_alert_run_duration_stays_under_the_sync_wait(self):
        # Duraciones en milisegundos, como las da Make. Cuenta solo la última ejecución terminada.
        logs = [{'eventType': 'EXECUTION_END', 'status': 1, 'timestamp': '2026-12-08T18:15:08Z', 'duration': 75711},
                {'eventType': 'MODIFY', 'timestamp': '2026-12-08T18:10:00Z'},
                {'eventType': 'EXECUTION_END', 'status': 1, 'timestamp': '2026-12-08T18:04:00Z', 'duration': 250000}]
        self.assertEqual(salud.check_duration(logs), [])
        self.assertEqual(salud.check_duration([]), [])
        slow = salud.check_duration(logs[1:])
        self.assertIn('del 08/12 18:04 UTC tardó 250 s', slow[0])

    def test_search_count_needs_the_actor_token(self):
        with patch('precio_entorno.apify_alertas.token', return_value=None):
            self.assertIn('falta APIFY_ALERTAS_TOKEN', salud.search_problems()[0])
        with patch('precio_entorno.apify_alertas.token', return_value='t'), \
                patch('precio_entorno.apify_alertas.last_searches', return_value=180):
            self.assertIn('Hay 180 búsquedas activas', salud.search_problems()[0])

    def test_blueprints_published_in_make_must_match_the_generator(self):
        hook = {'id': 1, 'url': WEBHOOK_MAKE}
        found = {NAMES['busquedas']: {'id': 10}, NAMES['alertas']: {'id': 20}}
        live = {10: make_escenarios.generated('busquedas', hook, 'equipo@example.com'),
                20: make_escenarios.generated('alertas', hook, 'equipo@example.com')}
        live[20]['flow'][2]['mapper'] = {'actorId': 'otro'}
        with patch.object(make_escenarios, 'find_hook', return_value=hook), \
                patch.object(make_escenarios, 'published', side_effect=live.get), \
                patch.dict('os.environ', {'MAKE_EQUIPO_EMAIL': 'equipo@example.com'}):
            problems = salud.check_blueprints(found)
        self.assertEqual(len(problems), 1)
        self.assertIn(f"«{NAMES['alertas']}» no coincide con make_escenarios.py en los módulos 3", problems[0])
        self.assertIn('actualizar-alertas', problems[0])
        with patch.object(make_escenarios, 'find_hook', return_value=hook), \
                patch('precio_entorno.ajustes.variable', return_value=''):
            self.assertIn('falta MAKE_EQUIPO_EMAIL', salud.check_blueprints(found)[0])

    def test_github_actions_skips_the_local_history(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / 'no-existe.jsonl'
            self.assertTrue(salud.check(NOW, history=missing, make=lambda: [], cycle=missing))  # sin historial: la captura no corrió
            self.assertEqual(salud.check(NOW, history=None, make=lambda: ['de Make']), ['de Make'])


class NotifyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name) / 'salud.json'
        self.sent = []

    def notify(self, problems, now=NOW):
        def post(url, body):
            self.sent.append(body)
            return 200
        return salud.notify(problems, now, WEBHOOK_MAKE, self.state, post=post)

    def test_writes_on_change_reminds_weekly_and_once_when_resolved(self):
        self.assertFalse(self.notify([])['enviado'])  # primera corrida limpia: nada que contar
        self.assertTrue(self.notify(['remax detenido'])['enviado'])
        self.assertFalse(self.notify(['remax detenido'], NOW + timedelta(days=2))['enviado'])
        self.assertTrue(self.notify(['remax detenido'], NOW + timedelta(days=7))['enviado'])
        self.assertTrue(self.notify(['remax detenido', 'Make apagado'], NOW + timedelta(days=8))['enviado'])
        self.assertTrue(self.notify([], NOW + timedelta(days=9))['enviado'])
        self.assertFalse(self.notify([], NOW + timedelta(days=10))['enviado'])
        self.assertEqual([b['tipo'] for b in self.sent], ['salud'] * 4)
        self.assertIn('1 problema en', self.sent[0]['asunto'])
        self.assertIn('2 problemas', self.sent[2]['asunto'])
        self.assertIn('volvieron a funcionar', self.sent[3]['asunto'])

    def test_problems_are_escaped_in_the_email(self):
        self.notify(['<script>x</script>'])
        self.assertIn('&lt;script&gt;', self.sent[0]['html'])

    def test_failed_delivery_is_retried_next_time(self):
        def down(url, body):
            raise OSError('sin red')
        result = salud.notify(['algo'], NOW, WEBHOOK_MAKE, self.state, post=down, sleep=lambda s: None)
        self.assertFalse(result['enviado'])
        self.assertFalse(self.state.exists())
