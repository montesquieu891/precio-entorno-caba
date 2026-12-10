"""Pruebas de lo que el servidor guarda entre pedidos (`servidor/recursos.py`)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from precio_entorno import comparables
from precio_entorno.servidor.recursos import Bases


class ComparacionesTests(unittest.TestCase):
    def test_each_listing_is_compared_once_until_the_base_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            bases = Bases(demo_path=Path(tmp) / 'demo.sqlite3')
            store = bases.store('demo', 'venta')
            own = bases.freshness(store, 'demo')['avisos']
            with patch.object(comparables, 'comparar_todos', wraps=comparables.comparar_todos) as spy:
                bases.comparisons(store, 'demo', own[:2], own)
                found = bases.comparisons(store, 'demo', own, own)
                bases.comparisons(store, 'demo', own, own)
                # Solo se comparan los que faltan, y un pedido repetido no compara nada.
                self.assertEqual([len(call.args[0]) for call in spy.call_args_list], [2, len(own) - 2])
                store.save_search('Almagro', 100_000, 40, 2)  # la base cambia: se vuelve a comparar
                renewed = bases.freshness(store, 'demo')['avisos']
                self.assertIsNot(renewed, own)
                bases.comparisons(store, 'demo', renewed, renewed)
                self.assertEqual(spy.call_count, 3)
            self.assertEqual(found, comparables.comparar_todos(own, own))


if __name__ == '__main__':
    unittest.main()
