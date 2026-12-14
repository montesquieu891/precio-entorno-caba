"""Pruebas de los blueprints de Make, sin red."""

import json
import unittest

from precio_entorno import make_escenarios as m

from ficticios import WEBHOOK_MAKE


KEY = 'clave-ficticia'


def result_route():
    """Módulos de la ruta `corrida` del escenario de búsquedas, por id."""
    bp = m.searches_blueprint(123, WEBHOOK_MAKE, 'equipo@example.com', KEY)
    return {item['id']: item for item in m.modules(bp['flow'][1]['routes'][4]['flow'])}


class BlueprintTests(unittest.TestCase):
    def test_actor_input_carries_criteria_but_never_the_email(self):
        bp = m.alerts_blueprint()
        by_id = {item['id']: item for item in m.modules(bp['flow'])}
        criteria = by_id[2]['mapper']['value']
        self.assertNotIn(f"`{m.COL['email']}`", criteria)
        self.assertIn(f"`{m.COL['barrio']}`", criteria)
        actor = by_id[3]['mapper'][f'inputBody{m.ACTOR_ID}']
        self.assertIn('"busquedas":[{{2.text}}]', actor)
        self.assertIn('"alertarPrimeraCorrida":false', actor)
        self.assertEqual(by_id[1]['mapper']['filter'], [[{'a': 'L', 'b': 'si', 'o': 'text:equal'}]])
        # El mail se busca recién en la ruta `corrida`, en la planilla, para el módulo de Gmail.
        route = result_route()
        self.assertEqual(route[18]['mapper']['to'], [f"{{{{17.`{m.COL['email']}`}}}}"])
        self.assertIn('?tipo=baja&id={{16.busqueda}}', route[18]['mapper']['content'])

    def test_the_scheduled_scenario_launches_the_actor_without_waiting(self):
        """D8: con `runSync`, Apify cortaba la espera de Make a los 300 s y las alertas de esa corrida se perdían.
        Ahora el escenario termina al lanzar el Actor y el resultado vuelve por el webhook de Apify."""
        bp = m.alerts_blueprint()
        self.assertEqual([item['id'] for item in m.modules(bp['flow'])], [1, 2, 3])
        self.assertIs(bp['flow'][2]['mapper']['runSync'], False)

    def test_the_result_route_only_takes_runs_signed_with_the_key(self):
        (check,) = result_route()[24]['filter']['conditions']
        self.assertEqual(check, [{'a': '{{1.tipo}}', 'b': 'corrida', 'o': 'text:equal'},
                                 {'a': '{{1.clave}}', 'b': KEY, 'o': 'text:equal'}])
        self.assertEqual(m.run_key('token-a'), m.run_key('token-a'))
        self.assertNotEqual(m.run_key('token-a'), m.run_key('token-b'))
        self.assertNotIn('token-a', m.run_key('token-a'))

    def test_failures_are_logged_and_reported(self):
        route = result_route()
        self.assertEqual(route[14]['mapper']['sheetId'], m.SHEET_RUNS)  # Toda corrida queda registrada.
        self.assertEqual(route[14]['mapper']['values']['3'], '{{1.run.id}}')
        self.assertEqual(route[15]['filter']['conditions'][0][0]['o'], 'text:notequal')
        self.assertEqual(route[16]['filter']['conditions'][0][0]['b'], 'SUCCEEDED')
        self.assertEqual(route[16]['mapper']['datasetId'], '{{1.run.defaultDatasetId}}')

    def test_a_run_without_alerts_sends_no_email(self):
        """Con el dataset vacío, el módulo de Apify igual entrega un paquete vacío. El 8/12/2026 eso llegó al
        Gmail sin destinatario («Recipient address required») y Make marcó la corrida con error."""
        route = result_route()
        self.assertEqual(route[17]['filter']['conditions'], [[{'a': '{{16.busqueda}}', 'b': '', 'o': 'exist'}]])
        self.assertEqual(route[18]['filter']['conditions'],
                         [[{'a': f"{{{{17.`{m.COL['email']}`}}}}", 'b': '', 'o': 'exist'}]])

    def test_a_failed_email_does_not_stop_the_run(self):
        """Un Gmail con error hacía fallar la ejecución entera, y a los tres errores seguidos Make apaga el escenario
        (D1). Ahora el correo y el registro en Sheets tienen un manejador que termina en «Ignorar»."""
        route = result_route()
        team, last = route[18]['onerror']
        self.assertEqual((team['module'], team['mapper']['to']), ('google-email:sendAnEmail', ['equipo@example.com']))
        self.assertIn('{{16.busqueda}}', team['mapper']['subject'])
        self.assertEqual(last['module'], 'builtin:Ignore')
        self.assertEqual([h['module'] for h in route[22]['onerror']], ['builtin:Ignore'])

    def test_drift_sees_what_a_run_does_and_ignores_the_canvas(self):
        """salud.py compara lo publicado en Make con este archivo: el blueprint es la única fuente del escenario."""
        expected = m.searches_blueprint(123, WEBHOOK_MAKE, 'equipo@example.com', KEY)
        live = json.loads(json.dumps(expected))
        for item in m.modules(live['flow']):
            item['metadata'] = {'designer': {'x': 0, 'y': 0}, 'restore': {}}  # Make lo agrega al guardar
        self.assertEqual(m.drift(live, expected), [])
        by_id = {item['id']: item for item in m.modules(live['flow'])}
        by_id[18]['mapper']['subject'] = 'Otro asunto'  # cambio a mano en el correo de cada búsqueda
        by_id[24]['filter'] = None  # sin la clave, cualquiera podría disparar correos
        del by_id[22]['onerror']  # se borra el manejador del registro: el módulo 23 desaparece
        self.assertEqual(m.drift(live, expected), [18, 23, 24])
        self.assertNotEqual(m.drift(expected, m.searches_blueprint(123, WEBHOOK_MAKE, 'equipo@example.com', 'otra')), [])

    def test_searches_router_separates_signup_confirmation_unsubscribe_and_health(self):
        bp = m.searches_blueprint(123, WEBHOOK_MAKE, 'equipo@example.com', KEY)
        router = bp['flow'][1]
        alta, confirmar, baja, salud, corrida = (route['flow'] for route in router['routes'])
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
        self.assertEqual(corrida[0]['filter']['conditions'][0][0]['b'], 'corrida')
        ids = [item['id'] for item in m.modules(bp['flow'])]
        self.assertEqual(len(ids), len(set(ids)))  # Make rechaza IDs de módulo repetidos.
        self.assertTrue(bp['metadata']['instant'])

    def test_sheet_names_are_ascii_and_blueprints_serialize(self):
        for name in (m.SHEET_SEARCHES, m.SHEET_RUNS, m.SHEET_ALERTS):
            self.assertTrue(name.isascii(), name)  # Make no lee rangos con tildes.
        for bp in (m.searches_blueprint(1, WEBHOOK_MAKE, 'e@example.com', KEY), m.alerts_blueprint(),
                   m.headers_blueprint()):
            json.loads(json.dumps(bp, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
