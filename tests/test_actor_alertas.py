"""Pruebas del núcleo del Actor de alertas, con sitios ficticios y sin red."""

import asyncio
import json
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from precio_entorno import actor_alertas, inmobiliarias, make_escenarios
from precio_entorno.actor_alertas import parse_input, publish, run
from precio_entorno.inmobiliarias import Blocked, PoliteClient, record

ROOT = Path(__file__).resolve().parents[1]

SEARCHES = [
    {'id': 1, 'operacion': 'venta', 'barrio': 'caballito', 'presupuesto': 110000, 'superficie': 40, 'ambientes': 2},
    {'id': 'b', 'operacion': 'venta', 'barrio': 'Almagro', 'presupuesto': 200000, 'superficie': 30, 'ambientes': 1,
     'ambientesOMas': True},
]


def site(listings):
    """Sitio ficticio: cada aviso es (id, barrio, precio, ambientes)."""
    def scrape(client, captured_at, max_listings, known=frozenset()):
        return [record('ficticia', i, f'https://example.invalid/{i}', captured_at, price=price, currency='USD',
                       covered_area_m2=45, rooms=rooms, neighborhood=hood)
                for i, hood, price, rooms in listings][:max_listings], Counter()
    return scrape


def blocked(client, captured_at, max_listings, known=frozenset()):
    raise Blocked('HTTP 403')


class ParseInputTests(unittest.TestCase):
    def test_defaults_and_normalized_searches(self):
        config = parse_input({'busquedas': SEARCHES, 'autorizacionConfirmada': True})
        self.assertEqual((config['max_listings'], config['alert_first']), (50, False))
        self.assertEqual(config['sites'], list(inmobiliarias.DEFAULT_SITES))
        first, second = config['searches']
        self.assertEqual((first['neighborhood'], first['currency'], first['or_more']), ('Caballito', 'USD', False))
        self.assertTrue(second['or_more'])

    def test_input_as_it_arrives_from_make_is_valid(self):
        """La entrada real: lo que arma el escenario de Make más los valores por defecto que completa Apify desde
        `input_schema.json`. El 8/12/2026 el esquema seguía con RE/MAX por defecto después de sacarlo del código
        y el Actor rechazaba toda corrida de Make."""
        schema = json.loads((ROOT / '.actor/input_schema.json').read_text(encoding='utf-8'))
        defaults = {name: p['default'] for name, p in schema['properties'].items() if 'default' in p}
        flow = make_escenarios.alerts_blueprint('https://ficticio.make.com/marcador', 'equipo@ficticio.invalid')['flow']
        body = next(m['mapper'][f'inputBody{make_escenarios.ACTOR_ID}'] for m in flow if m['module'] == 'apify:runActorNew')
        # Una fila de la planilla tal como la agrega el escenario de búsquedas (id como texto).
        row = ('{"id":"7","operacion":"venta","barrio":"Caballito","presupuesto":110000,"moneda":"USD",'
               '"superficie":40,"ambientes":2,"ambientesOMas":false}')
        config = parse_input(defaults | json.loads(body.replace('{{2.text}}', row)))
        self.assertEqual(config['sites'], list(inmobiliarias.DEFAULT_SITES))
        self.assertEqual([s['id'] for s in config['searches']], ['7'])

    def test_schema_limits_and_defaults_match_the_code(self):
        """El esquema de Apify y `parse_input` repiten límites y valores por defecto: tienen que decir lo mismo."""
        props = json.loads((ROOT / '.actor/input_schema.json').read_text(encoding='utf-8'))['properties']
        code = parse_input({'busquedas': SEARCHES, 'autorizacionConfirmada': True})
        self.assertEqual(props['maxAvisosPorSitio']['default'], code['max_listings'])
        self.assertEqual(props['maxAvisosPorSitio']['maximum'], actor_alertas.MAX_LISTINGS_PER_SITE)
        self.assertEqual(props['alertarPrimeraCorrida']['default'], code['alert_first'])
        self.assertNotIn('default', props['sitios'])  # Vacío = DEFAULT_SITES: el código es la única fuente.
        self.assertEqual(set(props) - {'busquedas', 'sitios', 'maxAvisosPorSitio', 'alertarPrimeraCorrida',
                                       'autorizacionConfirmada'}, set(), 'Campo nuevo en el esquema: sumalo acá.')

    def test_rejects_unsafe_or_invalid_input(self):
        ok = {'busquedas': SEARCHES, 'autorizacionConfirmada': True}
        cases = {
            'autorizacionConfirmada': {**ok, 'autorizacionConfirmada': False},
            'no habilitados': {**ok, 'sitios': ['zonaprop']},
            'barrio oficial': {**ok, 'busquedas': [{**SEARCHES[0], 'barrio': 'Gotham'}]},
            'moneda': {**ok, 'busquedas': [{**SEARCHES[0], 'moneda': 'ARS'}]},  # Venta solo en USD.
            'único': {**ok, 'busquedas': [SEARCHES[0], SEARCHES[0]]},
            'entre 1 y 200': {**ok, 'maxAvisosPorSitio': 500},
            'al menos una': {**ok, 'busquedas': []},
        }
        for message, raw in cases.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                parse_input(raw)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.client = PoliteClient(fetch=lambda url, params=None: (200, ''), pause_s=0, sleep=lambda s: None)

    def run_with(self, sites, seen, alert_first=False, max_listings=50, compare=None):
        with patch.dict(inmobiliarias.SITES, sites, clear=True), \
                patch('precio_entorno.actor_alertas.DEFAULT_SITES', tuple(sites)):
            config = parse_input({'busquedas': SEARCHES, 'autorizacionConfirmada': True, 'sitios': list(sites),
                                  'maxAvisosPorSitio': max_listings, 'alertarPrimeraCorrida': alert_first})
            return run(config, seen, client=self.client, echo=lambda line: None, now='2026-11-09T12:00:00+00:00',
                       compare=compare)

    def test_the_email_carries_the_web_comparison_once_per_operation(self):
        listings = [('1', 'Caballito', 100000, 2), ('3', 'Caballito', 105000, 2), ('5', 'Almagro', 120000, 4)]
        asked = []

        def compare(operation, found):
            asked.append((operation, sorted(l['id'] for l in found)))
            return {'metodo': 'Método de prueba.', 'comparaciones': {
                'ficticia:3': {'n': 12, 'posicion': 'debajo', 'precio_m2': 2000, 'mediana_m2': 2400,
                               'diferencia_pct': -17},
                'ficticia:5': {'n': 3, 'posicion': None, 'motivo': 'pocos'}}}
        items, _, summary = self.run_with({'ficticia': site(listings)}, {'venta': ['ficticia:1']}, compare=compare)
        # Una sola consulta con los avisos nuevos que encajan en alguna búsqueda.
        self.assertEqual(asked, [('venta', ['ficticia:3', 'ficticia:5'])])
        self.assertEqual(summary['operaciones']['venta']['comparacion'], '1 de 2 con posición')
        caballito, almagro = items
        self.assertIn('Más bajo que la mayoría · USD 2.000/m², −17 % vs. la mediana de 12 parecidos (USD 2.400/m²)',
                      caballito['texto'])
        self.assertIn('<em>Más bajo que la mayoría', caballito['html'])
        self.assertIn('Frente a parecidos: Método de prueba.', caballito['html'])
        # Con pocos parecidos no hay juicio: el aviso sale igual, con el pie de siempre.
        self.assertNotIn('<em>', almagro['html'])
        self.assertIn('Precios de publicación, no tasaciones.', almagro['html'])

    def test_without_the_web_the_alerts_still_go_out(self):
        listings = [('1', 'Caballito', 100000, 2), ('3', 'Caballito', 105000, 2)]

        def compare(operation, found):
            raise RuntimeError('la web respondió 503')
        items, _, summary = self.run_with({'ficticia': site(listings)}, {'venta': ['ficticia:1']}, compare=compare)
        self.assertEqual([i['avisos'] for i in items], [['ficticia:3']])
        self.assertNotIn('<em>', items[0]['html'])
        self.assertEqual(summary['estado'], 'ok')
        self.assertIn('la web respondió 503', summary['operaciones']['venta']['comparacion'])

    def test_first_run_is_a_baseline_and_then_only_new_matches_alert(self):
        listings = [('1', 'Caballito', 100000, 2), ('2', 'Almagro', 150000, 3)]
        items, seen, summary = self.run_with({'ficticia': site(listings)}, {})
        self.assertEqual((items, summary['alertas'], summary['operaciones']['venta']['linea_base']), ([], 0, True))
        self.assertEqual(seen, {'venta': ['ficticia:1', 'ficticia:2']})

        listings += [('3', 'Caballito', 105000, 2),   # encaja en la búsqueda 1
                     ('4', 'Caballito', 150000, 2),   # supera el presupuesto
                     ('5', 'Almagro', 120000, 4),     # encaja en la búsqueda b (ambientes o más)
                     ('6', 'Palermo', 90000, 2)]      # otro barrio
        items, seen, summary = self.run_with({'ficticia': site(listings)}, seen)
        self.assertEqual([(i['busqueda'], i['avisos']) for i in items], [(1, ['ficticia:3']), ('b', ['ficticia:5'])])
        self.assertEqual((summary['estado'], summary['alertas'], summary['busquedas_con_avisos']), ('ok', 2, 2))
        self.assertEqual(summary['operaciones']['venta']['nuevos'], 4)
        self.assertEqual(items[1]['descripcion'], 'Almagro · hasta USD 200.000 · 30 m² o más · 1 ambientes o más')
        self.assertEqual(items[0]['alertas'][0]['url'], 'https://example.invalid/3')
        self.assertEqual(len(seen['venta']), 6)

        again, _, summary = self.run_with({'ficticia': site(listings)}, seen)
        self.assertEqual((again, summary['alertas']), ([], 0))  # Nada se alerta dos veces.

    def test_one_search_can_follow_several_neighborhoods(self):
        searches = [{'id': 'v', 'operacion': 'venta', 'barrio': 'almagro, Caballito', 'presupuesto': 110000,
                     'superficie': 40, 'ambientes': 2}]
        listings = [('1', 'Caballito', 100000, 2), ('2', 'Almagro', 105000, 2), ('3', 'Palermo', 90000, 2)]
        with patch.dict(inmobiliarias.SITES, {'ficticia': site(listings)}, clear=True), \
                patch('precio_entorno.actor_alertas.DEFAULT_SITES', ('ficticia',)):
            config = parse_input({'busquedas': searches, 'autorizacionConfirmada': True, 'sitios': ['ficticia'],
                                  'alertarPrimeraCorrida': True})
            items, _, _ = run(config, {}, client=self.client, echo=lambda line: None, now='2026-12-14T12:00:00+00:00')
        self.assertEqual(config['searches'][0]['neighborhood'], 'Almagro, Caballito')
        self.assertEqual([i['avisos'] for i in items], [['ficticia:1', 'ficticia:2']])
        self.assertTrue(items[0]['descripcion'].startswith('Almagro, Caballito · hasta USD 110.000'))
        with self.assertRaisesRegex(ValueError, 'lista de hasta 5'):
            parse_input({'busquedas': [dict(searches[0], barrio='Almagro, Narnia')], 'autorizacionConfirmada': True})

    def test_alert_first_run_when_asked(self):
        items, _, _ = self.run_with({'ficticia': site([('1', 'Caballito', 100000, 2)])}, {}, alert_first=True)
        self.assertEqual([i['avisos'] for i in items], [['ficticia:1']])

    def test_blocked_site_marks_partial_and_keeps_other_sites(self):
        sites = {'bloqueada': blocked, 'ficticia': site([('1', 'Caballito', 100000, 2)])}
        items, seen, summary = self.run_with(sites, {'venta': []})
        self.assertEqual(summary['estado'], 'parcial')
        self.assertEqual(summary['operaciones']['venta']['sitios']['bloqueada'], 'detenido: HTTP 403')
        self.assertEqual([i['avisos'] for i in items], [['ficticia:1']])

    def test_deadline_delays_the_unfinished_site_instead_of_losing_its_alerts(self):
        listings = [('1', 'Caballito', 100000, 2)]

        def slow(client, captured_at, max_listings, known=frozenset()):
            client.get('https://lenta.invalid/avisos')
            return site([('2', 'Almagro', 150000, 3)])(client, captured_at, max_listings, known)

        sites = {'ficticia': site(listings), 'lenta': slow}
        with patch.dict(inmobiliarias.SITES, sites, clear=True), \
                patch('precio_entorno.actor_alertas.DEFAULT_SITES', tuple(sites)):
            config = parse_input({'busquedas': SEARCHES, 'autorizacionConfirmada': True, 'sitios': list(sites)})
            vencido = time.monotonic() - 1
            items, seen, summary = run(config, {'venta': []}, client=self.client, echo=lambda line: None,
                                       deadline=vencido)
            self.assertEqual(summary['estado'], 'parcial')
            self.assertTrue(summary['operaciones']['venta']['sitios']['lenta'].startswith('detenido: Se terminó'))
            self.assertEqual(seen, {'venta': ['ficticia:1']})  # lo de la lenta no queda visto

            items, seen, summary = run(config, seen, client=self.client, echo=lambda line: None)
        self.assertEqual([i['avisos'] for i in items], [['ficticia:2']])  # llega en la corrida siguiente
        self.assertIsNone(self.client.deadline)

    def test_the_baseline_run_has_no_deadline(self):
        def asks(client, captured_at, max_listings, known=frozenset()):
            client.get('https://lenta.invalid/avisos')
            return site([('1', 'Caballito', 100000, 2)])(client, captured_at, max_listings, known)

        with patch.dict(inmobiliarias.SITES, {'lenta': asks}, clear=True), \
                patch('precio_entorno.actor_alertas.DEFAULT_SITES', ('lenta',)):
            config = parse_input({'busquedas': SEARCHES, 'autorizacionConfirmada': True, 'sitios': ['lenta']})
            _, seen, summary = run(config, {}, client=self.client, echo=lambda line: None,
                                   deadline=time.monotonic() - 1)
        self.assertEqual((summary['estado'], seen), ('ok', {'venta': ['ficticia:1']}))

    def test_unexpected_failure_is_reported_and_seen_state_untouched(self):
        with patch('precio_entorno.actor_alertas.parse_listings', side_effect=OSError('disco lleno')):
            items, seen, summary = self.run_with({'ficticia': site([('1', 'Caballito', 100000, 2)])}, {'venta': ['x']})
        self.assertEqual((items, seen), ([], {}))
        self.assertEqual((summary['estado'], summary['error']), ('error', 'OSError: disco lleno'))


class PublishTests(unittest.TestCase):
    """Entrega «al menos una vez»: los IDs vistos se guardan solo después de publicar."""

    def run_publish(self, items, fail=False, calls=None):
        calls = [] if calls is None else calls

        async def push_data(data):
            calls.append(('publicar', len(data)))
            if fail:
                raise RuntimeError('Apify no recibió el dataset')

        async def save_seen(operation, record):
            calls.append(('vistos', operation, record['ids']))

        asyncio.run(publish(push_data, save_seen, items, {'venta': ['a:1', 'a:2']}, '2026-12-07'))
        return calls

    def test_seen_ids_are_saved_after_publishing(self):
        self.assertEqual(self.run_publish([{'busqueda': 1}]),
                         [('publicar', 1), ('vistos', 'venta', ['a:1', 'a:2'])])

    def test_a_failed_publish_does_not_mark_listings_as_seen(self):
        calls = []
        with self.assertRaises(RuntimeError):
            self.run_publish([{'busqueda': 1}], fail=True, calls=calls)
        self.assertEqual(calls, [('publicar', 1)])

    def test_without_new_items_only_the_seen_ids_are_saved(self):
        self.assertEqual(self.run_publish([]), [('vistos', 'venta', ['a:1', 'a:2'])])


if __name__ == '__main__':
    unittest.main()
