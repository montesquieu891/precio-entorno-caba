"""Caracterización del punto de entrada del Actor de alertas (`actor_main.main`).

Fija el comportamiento actual con un `apify` ficticio, sin red ni plataforma: qué lee, en qué orden escribe y
cómo termina cuando la entrada es inválida o la corrida falla. El núcleo (`actor_alertas`) tiene sus propias
pruebas; acá solo se mira la orquestación con el SDK.
"""

import asyncio
import importlib
import sys
import time
import types
import unittest
from unittest.mock import patch

from precio_entorno import actor_alertas

ENTRADA = {'autorizacionConfirmada': True, 'busquedas': [
    {'id': 1, 'operacion': 'venta', 'barrio': 'Caballito', 'presupuesto': 110000},
    {'id': 2, 'operacion': 'alquiler', 'barrio': 'Almagro', 'presupuesto': 900000, 'moneda': 'ARS'},
]}


class Almacen:
    def __init__(self, registro, datos):
        self.registro, self.datos = registro, datos

    async def get_value(self, clave):
        self.registro.append(('leer', clave))
        return self.datos.get(clave)

    async def set_value(self, clave, valor):
        self.registro.append(('guardar vistos', clave, valor['ids']))


class ActorFicticio:
    """Imita lo que `actor_main` usa de `apify.Actor`, y anota cada llamada en orden."""

    def __init__(self, entrada, vistos=None):
        self.entrada, self.registro, self.vistos = entrada, [], vistos or {}
        self.log = types.SimpleNamespace(info=lambda linea: self.registro.append(('log', linea)))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *error):
        return False

    async def get_input(self):
        return self.entrada

    async def set_value(self, clave, valor):
        self.registro.append(('registro', clave, valor))

    async def open_key_value_store(self, name):
        self.registro.append(('abrir almacén', name))
        return Almacen(self.registro, self.vistos)

    async def push_data(self, items):
        self.registro.append(('publicar', len(items)))

    async def set_status_message(self, mensaje):
        self.registro.append(('estado', mensaje))


def cargar_actor_main():
    """Importa `actor_main` con un módulo `apify` ficticio: el SDK no es dependencia del producto."""
    with patch.dict(sys.modules, {'apify': types.SimpleNamespace(Actor=None)}):
        sys.modules.pop('precio_entorno.actor_main', None)
        return importlib.import_module('precio_entorno.actor_main')


actor_main = cargar_actor_main()


def resumen(estado='ok', **extra):
    return {'estado': estado, 'fecha': '2026-12-08', 'alertas': 1, 'busquedas_con_avisos': 1, 'busquedas': 2,
            **extra}


class ActorMainTests(unittest.TestCase):
    def correr(self, actor, resultado):
        llamadas = []

        def run(config, seen, client, log, deadline, compare):
            # El correo lleva el juicio de la web: el Actor le pasa al núcleo la comparación por HTTP.
            self.assertIs(compare, actor_main.compare_on_the_web)
            llamadas.append((config, seen, deadline - time.monotonic()))
            return resultado
        with patch.object(actor_main, 'Actor', actor), patch.object(actor_main, 'run', run):
            asyncio.run(actor_main.main())
        return llamadas

    def test_la_comparacion_se_pide_a_la_web_con_los_campos_del_aviso(self):
        pedidos = []

        def post(url, body):
            pedidos.append((url, body))
            return 200, '{"metodo": "m", "comparaciones": {}}'
        aviso = {'id': 'a:1', 'neighborhood': 'Almagro', 'currency': 'USD', 'price': 100000, 'covered_area': 40,
                 'rooms': 2, 'age_years': 30, 'url': 'https://example.invalid/1'}
        self.assertEqual(actor_main.compare_on_the_web('venta', [aviso], post), {'metodo': 'm', 'comparaciones': {}})
        url, body = pedidos[0]
        self.assertTrue(url.startswith('https://precio-entorno-caba.vercel.app/api/comparar?'))
        self.assertIn('operacion=venta', url)
        # Solo lo que hace falta para comparar: ni el enlace ni nada de la búsqueda.
        self.assertEqual(body, {'avisos': [{'id': 'a:1', 'barrio': 'Almagro', 'moneda': 'USD', 'precio': 100000,
                                            'superficie': 40, 'ambientes': 2, 'antiguedad': 30}]})
        with self.assertRaisesRegex(RuntimeError, '503'):
            actor_main.compare_on_the_web('venta', [aviso], lambda url, body: (503, ''))

    def test_el_pedido_a_la_web_va_sin_sigilo_con_el_agente_del_proyecto_y_plazo(self):
        recibido = {}

        def post(url, **kwargs):
            recibido.update(kwargs, url=url)
            return types.SimpleNamespace(status=200, body=b'{"ok": 1}')
        with patch('scrapling.fetchers.Fetcher.post', post):
            self.assertEqual(actor_main._post('https://example.invalid/api', {'avisos': []}), (200, '{"ok": 1}'))
        self.assertEqual((recibido['json'], recibido['stealthy_headers'], recibido['impersonate']),
                         ({'avisos': []}, False, None))
        self.assertEqual(recibido['timeout'], actor_main.COMPARE_TIMEOUT_S)
        self.assertIn('precio-entorno-caba', recibido['headers']['User-Agent'])

    def test_entrada_invalida_deja_el_error_en_output_y_falla(self):
        actor = ActorFicticio({'busquedas': ENTRADA['busquedas']})
        with self.assertRaises(ValueError):
            self.correr(actor, None)
        self.assertEqual(len(actor.registro), 1)
        clave, valor = actor.registro[0][1:]
        self.assertEqual((clave, valor['estado']), ('OUTPUT', 'error'))
        self.assertTrue(valor['error'].startswith('Entrada inválida: Falta «autorizacionConfirmada»'))

    def test_corrida_ok_lee_vistos_publica_antes_de_guardar_y_resume(self):
        actor = ActorFicticio(ENTRADA, vistos={'vistos-venta': {'ids': ['a:1']}})
        items = [{'busqueda': 1, 'avisos': ['a:2']}]
        nuevos = {'venta': ['a:1', 'a:2'], 'alquiler': ['b:1']}
        llamadas = self.correr(actor, (items, nuevos, resumen()))
        # Una operación sin registro previo llega como None: es la primera corrida (línea de base).
        self.assertEqual(llamadas[0][1], {'alquiler': None, 'venta': ['a:1']})
        # El plazo de captura se cuenta desde que arranca el Actor.
        self.assertTrue(0 < llamadas[0][2] <= actor_alertas.CAPTURE_BUDGET_S)
        self.assertEqual(actor.registro, [
            ('abrir almacén', 'precio-entorno-vistos'),
            ('leer', 'vistos-alquiler'), ('leer', 'vistos-venta'),
            ('publicar', 1),
            ('guardar vistos', 'vistos-venta', ['a:1', 'a:2']),
            ('guardar vistos', 'vistos-alquiler', ['b:1']),
            ('registro', 'OUTPUT', resumen()),
            ('estado', 'ok · 1 alertas en 1 de 2 búsquedas'),
        ])

    def test_corrida_con_error_deja_resumen_y_termina_en_falla(self):
        actor = ActorFicticio(ENTRADA)
        with self.assertRaisesRegex(RuntimeError, 'OSError: disco lleno'):
            self.correr(actor, ([], {}, resumen('error', error='OSError: disco lleno', alertas=0,
                                                 busquedas_con_avisos=0)))
        pasos = [paso[0] for paso in actor.registro]
        self.assertNotIn('publicar', pasos)
        self.assertNotIn('guardar vistos', pasos)
        self.assertEqual(pasos[-2:], ['registro', 'estado'])
        self.assertEqual(actor.registro[-1][1], 'error · 0 alertas en 0 de 2 búsquedas')


if __name__ == '__main__':
    unittest.main()
