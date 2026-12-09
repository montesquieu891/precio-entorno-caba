"""Pruebas de los blueprints de Make, sin red."""

import json
import unittest

from precio_entorno import make_escenarios as m

from ficticios import WEBHOOK_MAKE


class BlueprintTests(unittest.TestCase):
    def test_actor_input_carries_criteria_but_never_the_email(self):
        bp = m.alerts_blueprint(WEBHOOK_MAKE, 'equipo@example.com')
        by_id = {item['id']: item for item in m.modules(bp['flow'])}
        criteria = by_id[2]['mapper']['value']
        self.assertNotIn(f"`{m.COL['email']}`", criteria)
        self.assertIn(f"`{m.COL['barrio']}`", criteria)
        actor = by_id[3]['mapper'][f'inputBody{m.ACTOR_ID}']
        self.assertIn('"busquedas":[{{2.text}}]', actor)
        self.assertIn('"alertarPrimeraCorrida":false', actor)
        # El mail se busca recién después, en la planilla, para el módulo de Gmail.
        self.assertEqual(by_id[7]['mapper']['to'], [f"{{{{6.`{m.COL['email']}`}}}}"])
        self.assertIn('?tipo=baja&id={{5.busqueda}}', by_id[7]['mapper']['content'])
        self.assertEqual(by_id[1]['mapper']['filter'], [[{'a': 'L', 'b': 'si', 'o': 'text:equal'}]])

    def test_failures_are_logged_and_reported(self):
        bp = m.alerts_blueprint(WEBHOOK_MAKE, 'equipo@example.com')
        by_id = {item['id']: item for item in m.modules(bp['flow'])}
        self.assertEqual(by_id[4]['mapper']['sheetId'], m.SHEET_RUNS)  # Toda corrida queda registrada.
        self.assertEqual(by_id[9]['filter']['conditions'][0][0]['o'], 'text:notequal')
        self.assertEqual(by_id[5]['filter']['conditions'][0][0]['b'], 'SUCCEEDED')

    def test_a_run_without_alerts_sends_no_email(self):
        """Con el dataset vacío, el módulo de Apify igual entrega un paquete vacío. El 8/12/2026 eso llegó al
        Gmail sin destinatario («Recipient address required») y Make marcó la corrida con error."""
        bp = m.alerts_blueprint(WEBHOOK_MAKE, 'equipo@example.com')
        by_id = {item['id']: item for item in m.modules(bp['flow'])}
        self.assertEqual(by_id[6]['filter']['conditions'], [[{'a': '{{5.busqueda}}', 'b': '', 'o': 'exist'}]])
        self.assertEqual(by_id[7]['filter']['conditions'],
                         [[{'a': f"{{{{6.`{m.COL['email']}`}}}}", 'b': '', 'o': 'exist'}]])

    def test_a_failed_email_does_not_stop_the_run(self):
        """Un Gmail con error hacía fallar la ejecución entera, y a los tres errores seguidos Make apaga el escenario
        (D1). Ahora el correo y el registro en Sheets tienen un manejador que termina en «Ignorar»."""
        bp = m.alerts_blueprint(WEBHOOK_MAKE, 'equipo@example.com')
        by_id = {item['id']: item for item in m.modules(bp['flow'])}
        team, last = by_id[7]['onerror']
        self.assertEqual((team['module'], team['mapper']['to']), ('google-email:sendAnEmail', ['equipo@example.com']))
        self.assertIn('{{5.busqueda}}', team['mapper']['subject'])
        self.assertEqual(last['module'], 'builtin:Ignore')
        self.assertEqual([h['module'] for h in by_id[10]['onerror']], ['builtin:Ignore'])
        ids = [item['id'] for item in m.modules(bp['flow'])]
        self.assertEqual(len(ids), len(set(ids)))  # Make rechaza un blueprint con IDs repetidos.

    def test_drift_sees_what_a_run_does_and_ignores_the_canvas(self):
        """salud.py compara lo publicado en Make con este archivo: el blueprint es la única fuente del escenario."""
        expected = m.alerts_blueprint(WEBHOOK_MAKE, 'equipo@example.com')
        live = json.loads(json.dumps(expected))
        for item in m.modules(live['flow']):
            item['metadata'] = {'designer': {'x': 0, 'y': 0}, 'restore': {}}  # Make lo agrega al guardar
        self.assertEqual(m.drift(live, expected), [])
        by_id = {item['id']: item for item in m.modules(live['flow'])}
        by_id[7]['mapper']['subject'] = 'Otro asunto'  # cambio a mano en el correo de cada búsqueda
        by_id[3]['filter'] = None
        del by_id[10]['onerror']  # se borra el manejador del registro: el módulo 14 desaparece
        self.assertEqual(m.drift(live, expected), [3, 7, 14])

    def test_searches_router_separates_signup_confirmation_unsubscribe_and_health(self):
        bp = m.searches_blueprint(123, WEBHOOK_MAKE, 'equipo@example.com')
        router = bp['flow'][1]
        alta, confirmar, baja, salud = (route['flow'] for route in router['routes'])
        self.assertEqual(salud[0]['filter']['conditions'][0][0]['b'], 'salud')
        self.assertEqual(salud[1]['mapper']['to'], ['equipo@example.com'])
        self.assertEqual((salud[1]['mapper']['subject'], salud[1]['mapper']['content']), ('{{1.asunto}}', '{{1.html}}'))
        self.assertEqual(alta[0]['filter']['conditions'][0][0]['b'], 'alta')
        # Doble confirmación: el alta queda pendiente, y el escenario de alertas solo lee `activa` = si.
        self.assertEqual(alta[0]['mapper']['values'][str(m.COL['activa'])], 'pendiente')
        email = alta[2]['mapper']
        self.assertEqual(email['to'], ['{{1.email}}'])
        self.assertIn(f'{WEBHOOK_MAKE}?tipo=confirmar&id={{{{1.busqueda.id}}}}', email['content'])
        self.assertEqual(confirmar[0]['filter']['conditions'][0][0]['b'], 'confirmar')
        self.assertEqual(confirmar[0]['mapper']['filter'],
                         [[{'a': 'A', 'b': '{{1.id}}', 'o': 'text:equal'},
                           {'a': m.LETTER['activa'], 'b': 'pendiente', 'o': 'text:equal'}]])
        self.assertEqual(confirmar[1]['mapper']['values'], {str(m.COL['activa']): 'si'})
        self.assertEqual(baja[0]['filter']['conditions'][0][0]['b'], 'baja')
        self.assertEqual(baja[1]['mapper']['values'][str(m.COL['activa'])], 'no')
        ids = [item['id'] for item in m.modules(bp['flow'])]
        self.assertEqual(len(ids), len(set(ids)))  # Make rechaza IDs de módulo repetidos.
        self.assertTrue(bp['metadata']['instant'])

    def test_sheet_names_are_ascii_and_blueprints_serialize(self):
        for name in (m.SHEET_SEARCHES, m.SHEET_RUNS, m.SHEET_ALERTS):
            self.assertTrue(name.isascii(), name)  # Make no lee rangos con tildes.
        for bp in (m.searches_blueprint(1, WEBHOOK_MAKE, 'e@example.com'), m.alerts_blueprint(WEBHOOK_MAKE, 'e@example.com'),
                   m.headers_blueprint()):
            json.loads(json.dumps(bp, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
