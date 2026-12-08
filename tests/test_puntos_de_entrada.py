"""Los puntos de entrada del producto solo orquestan (criterio C1), igual que el `main.py` del Actor.

Límites: hasta 30 sentencias de lógica (sin contar imports, docstrings ni definiciones), hasta 3 funciones y
a lo sumo un nivel de bucle. La lógica vive en `precio_entorno/panel/` (Streamlit) y en
`precio_entorno/servidor/` (API).
"""

import ast
import unittest
from pathlib import Path

from test_bucles_anidados import depth

ROOT = Path(__file__).resolve().parents[1]
ENTRY_POINTS = ('app.py', 'precio_entorno/api.py')
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def is_logic(node):
    docstring = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    return isinstance(node, ast.stmt) and not docstring and not isinstance(
        node, (ast.Import, ast.ImportFrom, *FUNCTIONS))


class EntryPointTests(unittest.TestCase):
    def test_entry_points_only_orchestrate(self):
        for name in ENTRY_POINTS:
            tree = ast.parse((ROOT / name).read_text(encoding='utf-8'))
            nodes = list(ast.walk(tree))
            with self.subTest(name):
                self.assertLessEqual(sum(map(is_logic, nodes)), 30)
                self.assertLessEqual(sum(isinstance(n, FUNCTIONS) for n in nodes), 3)
                self.assertLessEqual(max(map(depth, [tree, *filter(lambda n: isinstance(n, FUNCTIONS), nodes)])), 1)


if __name__ == '__main__':
    unittest.main()
