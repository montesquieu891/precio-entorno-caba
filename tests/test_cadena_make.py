"""Contrato de punta a punta de la cadena de alertas, sin red.

Una búsqueda con aviso por correo atraviesa cinco piezas que tienen que coincidir:
la web (`make_webhook.subscription`) → el escenario de búsquedas (`searches_blueprint`) → la planilla
(`SEARCH_COLUMNS`) → el escenario de alertas (`alerts_blueprint` y `input_schema.json`) → el Actor
(`actor_alertas.parse_input` y `run`) → el webhook de Apify (`apify_alertas.webhook_spec`) → la ruta `corrida`
del escenario de búsquedas (dataset, correo y fila de alerta).

La prueba resuelve las plantillas de los blueprints igual que Make, con las formas que usan hoy. Una
forma nueva hace fallar la prueba a propósito, para que se agregue acá. Así un cambio de nombre o de
columna en una sola pieza se nota antes de llegar a producción (ver D1 en docs/TECH-DEBT.md).
"""

import json
import re
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from precio_entorno import inmobiliarias, make_escenarios as m, make_webhook
from precio_entorno.actor_alertas import parse_input, run
from precio_entorno.apify_alertas import webhook_spec
from precio_entorno.inmobiliarias import PoliteClient, record

from ficticios import WEBHOOK_MAKE

ROOT = Path(__file__).resolve().parents[1]
KEY = 'clave-ficticia'
TEMPLATE = re.compile(r'\{\{(.*?)\}\}')
IF_TRUE_FALSE = re.compile(r'if\((\S+); "true"; "false"\)')


def modules(flow):
    for item in flow:
        yield item
        yield from (module for route in item.get('routes', []) for module in modules(route['flow']))


def by_id(bp):
    return {item['id']: item for item in modules(bp['flow'])}


def lookup(path, scope):
    """`1.busqueda.id` o "1.`10`": módulo, y después claves (las de un número van entre comillas invertidas)."""
    head, _, rest = path.partition('.')
    value = scope[int(head)]
    for part in re.findall(r'`([^`]+)`|([^.`]+)', rest):
        # Make deja vacío un campo que no existe; las aserciones sobre el contenido detectan un nombre cambiado.
        value = value.get(part[0] or part[1]) if isinstance(value, dict) else None
    return value


def as_text(value):
    """Cómo escribe Make un valor en una plantilla de texto."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return '' if value is None else str(value)


def resolve(template, scope):
    def expression(match):
        expr = match.group(1)
        if expr.startswith('formatDate(now;'):
            return '2026-12-08 09:00'
        condition = IF_TRUE_FALSE.fullmatch(expr)
        if condition:
            return 'true' if lookup(condition.group(1), scope) else 'false'
        if not re.fullmatch(r'\d+(\.(`[^`]+`|[\w]+))+', expr):
            raise AssertionError(f'Forma de plantilla sin soporte en la prueba: {{{{{expr}}}}}')
        return as_text(lookup(expr, scope))
    return TEMPLATE.sub(expression, template)


def holds(condition, scope):
    left = resolve(condition['a'], scope)
    return {'text:equal': lambda: left == condition['b'], 'text:notequal': lambda: left != condition['b'],
            'text:pattern': lambda: re.search(condition['b'], left) is not None, 'exist': lambda: left != ''
            }[condition['o']]()


def passes(filter_, scope):
    """Filtro de Make con condiciones `text:equal`, `text:notequal`, `text:pattern` y `exist`, todas unidas con Y
    (una sola fila)."""
    if not filter_:
        return True
    (conditions,) = filter_['conditions']
    return all(holds(condition, scope) for condition in conditions)


def webhook_body(key, run):
    """El cuerpo que manda el webhook de Apify: su plantilla con la corrida en lugar de `{{resource}}`."""
    template = webhook_spec(WEBHOOK_MAKE, key)['payloadTemplate']
    return json.loads(template.replace('{{eventType}}', '"ACTOR.RUN.SUCCEEDED"').replace('{{resource}}',
                                                                                        json.dumps(run)))


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.searches = by_id(m.searches_blueprint(1, WEBHOOK_MAKE, 'equipo@ficticio.invalid', KEY))
        self.alerts = by_id(m.alerts_blueprint())
        search = {'barrio': 'Caballito', 'presupuesto': 1500000, 'moneda': 'ARS', 'superficie': 40, 'ambientes': 2,
                  'ambientes_o_mas': False}
        self.signup = make_webhook.subscription('Ab3_x9', 'alquiler', search, 'persona@ficticio.invalid',
                                                '2026-12-08T12:00:00+00:00')

    def sheet_row(self):
        """La fila que el escenario de búsquedas agrega con el alta y después confirma."""
        alta = self.searches[3]
        self.assertTrue(passes(alta['filter'], {1: self.signup}))
        values = alta['mapper']['values']
        self.assertEqual(len(values), len(m.SEARCH_COLUMNS))
        row = [resolve(values[str(i)], {1: self.signup}) for i in range(len(m.SEARCH_COLUMNS))]
        self.assertEqual(row[m.COL['activa']], 'pendiente')  # Sin confirmar, el escenario de alertas no la lee.
        confirm = {1: {'tipo': 'confirmar', 'id': self.signup['busqueda']['id']}}
        self.assertTrue(passes(self.searches[9]['filter'], confirm))
        for column, value in self.searches[10]['mapper']['values'].items():
            row[int(column)] = value
        return row

    def actor_input(self, row):
        """Lo que recibe el Actor: el cuerpo del escenario de alertas más los valores por defecto del esquema."""
        (condition,), = self.alerts[1]['mapper']['filter']
        self.assertEqual((m.LETTER['activa'], row[m.COL['activa']]), (condition['a'], condition['b']))
        cells = {1: {str(i): value for i, value in enumerate(row)}}
        text = resolve(self.alerts[2]['mapper']['value'], cells)
        self.assertTrue(passes(self.alerts[3]['filter'], {2: {'text': text}}))
        body = resolve(self.alerts[3]['mapper'][f'inputBody{m.ACTOR_ID}'], {2: {'text': text}})
        schema = json.loads((ROOT / '.actor/input_schema.json').read_text(encoding='utf-8'))
        defaults = {name: p['default'] for name, p in schema['properties'].items() if 'default' in p}
        return defaults | json.loads(body)

    def test_a_web_signup_reaches_the_actor_with_the_same_criteria_and_never_the_email(self):
        row = self.sheet_row()
        raw = self.actor_input(row)
        self.assertNotIn('persona@ficticio.invalid', json.dumps(raw))
        (search,) = parse_input(raw)['searches']
        self.assertEqual(search, {'id': 'Ab3_x9', 'operation': 'alquiler', 'neighborhood': 'Caballito',
                                  'neighborhoods': ('Caballito',), 'currency': 'ARS', 'budget': 1500000,
                                  'min_area': 40, 'rooms': 2, 'or_more': False})

    def test_an_alert_for_several_neighborhoods_crosses_make_unchanged(self):
        # Varios barrios viajan en el mismo campo: la fila de la planilla y la entrada del Actor no cambian de forma.
        search = {'barrio': 'Almagro, Caballito', 'presupuesto': 1500000, 'moneda': 'ARS', 'superficie': 40,
                  'ambientes': 2, 'ambientes_o_mas': False}
        self.signup = make_webhook.subscription('Ab3_x9', 'alquiler', search, 'persona@ficticio.invalid',
                                                '2026-12-08T12:00:00+00:00')
        row = self.sheet_row()
        self.assertEqual(row[m.COL['barrio']], 'Almagro, Caballito')
        (parsed,) = parse_input(self.actor_input(row))['searches']
        self.assertEqual((parsed['neighborhood'], parsed['neighborhoods']), ('Almagro, Caballito', ('Almagro', 'Caballito')))

    def test_an_actor_alert_reaches_the_person_and_the_alerts_sheet(self):
        row = self.sheet_row()
        config = parse_input(self.actor_input(row))

        def site(client, captured_at, max_listings, known=frozenset(), operation='venta'):
            return [record('ficticia', '1', 'https://example.invalid/1', captured_at, operation, price=1400000,
                           currency='ARS', covered_area_m2=45, rooms=2, neighborhood='Caballito')], Counter()
        with patch.dict(inmobiliarias.SITES, {'ficticia': site}, clear=True), \
                patch('precio_entorno.actor_alertas.DEFAULT_SITES', ('ficticia',)):
            config['sites'] = ['ficticia']
            client = PoliteClient(fetch=lambda url, params=None: (200, ''), pause_s=0, sleep=lambda s: None)
            items, _, summary = run(config, {'alquiler': []}, client=client, echo=lambda line: None,
                                    now='2026-12-08T12:00:00+00:00')
        self.assertEqual(summary['alertas'], 1)
        (item,) = items
        # Apify avisa el fin de la corrida a la ruta `corrida`, que la acepta solo con la clave.
        notice = {1: webhook_body(KEY, {'id': 'r1', 'status': 'SUCCEEDED', 'defaultDatasetId': 'd1'})}
        self.assertTrue(passes(self.searches[24]['filter'], notice))
        self.assertFalse(passes(self.searches[24]['filter'], {1: webhook_body('otra', notice[1]['run'])}))
        self.assertEqual(resolve(self.searches[16]['mapper']['datasetId'], notice), 'd1')
        self.assertTrue(passes(self.searches[16]['filter'], notice))
        # La fila se busca por el id que devuelve el Actor: tiene que ser el mismo texto que quedó en la planilla.
        scope = {16: item, 17: {str(i): value for i, value in enumerate(row)}}
        self.assertTrue(passes(self.searches[17]['filter'], scope))
        find = self.searches[17]['mapper']['filter'][0]
        self.assertEqual({c['a']: resolve(c['b'], scope) for c in find},
                         {m.LETTER['id']: row[m.COL['id']], m.LETTER['activa']: 'si'})
        email = self.searches[18]
        self.assertTrue(passes(email['filter'], scope))
        self.assertEqual([resolve(to, scope) for to in email['mapper']['to']], ['persona@ficticio.invalid'])
        self.assertIn('Caballito', resolve(email['mapper']['subject'], scope))
        self.assertIn('https://example.invalid/1', resolve(email['mapper']['content'], scope))
        # Una fila por aviso en la pestaña de alertas: cada campo que lee Make existe en la alerta.
        (alert,) = lookup(self.searches[21]['mapper']['array'].strip('{}'), scope)
        cells = [resolve(v, {21: alert}) for v in self.searches[22]['mapper']['values'].values()]
        self.assertEqual(cells[1:5], ['alquiler', 'Ab3_x9', 'ficticia:1', 'Caballito'])

    def test_a_run_without_alerts_stops_before_any_email(self):
        empty = {16: {}, 17: {}}
        self.assertFalse(passes(self.searches[17]['filter'], empty))


if __name__ == '__main__':
    unittest.main()
