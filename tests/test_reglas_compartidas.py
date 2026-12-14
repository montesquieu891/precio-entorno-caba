"""Reglas de negocio que se leen en más de un lugar: la fuente es `contrato.py` y el resto tiene que coincidir.

Regla de la fase 2 (docs/ARCHITECTURE.md): si un valor vive en dos archivos, o se deja una sola fuente o una
prueba compara los dos lados. La web en JavaScript no puede importar Python, así que acá se compara su texto.
"""

import re
import unittest
from pathlib import Path

from precio_entorno import contrato
from precio_entorno.servidor.contexto import CURRENCIES

ROOT = Path(__file__).resolve().parents[1]


class MonedasPorOperacionTests(unittest.TestCase):
    def combinations(self):
        return {(op, currency) for op, currencies in CURRENCIES.items() for currency in currencies}

    def test_the_server_reads_the_currencies_of_the_contract(self):
        self.assertEqual(CURRENCIES, {'venta': ('USD',), 'alquiler': ('ARS', 'USD')})
        self.assertEqual(self.combinations(), set(contrato.PRICE_RANGES))

    def test_the_web_has_a_starting_budget_for_every_combination_and_no_other(self):
        app = (ROOT / 'web/js/precios.js').read_text(encoding='utf-8')
        budget = re.search(r'const PRESUPUESTO = \{(.*?)\};', app).group(1)
        keys = {tuple(k.split('-')) for k in re.findall(r"'(\w+-\w+)'\s*:", budget)}
        self.assertEqual(keys, self.combinations(),
                         'PRESUPUESTO en web/js/precios.js no tiene las mismas operaciones y monedas que contrato.py.')


if __name__ == '__main__':
    unittest.main()
