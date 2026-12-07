"""Sin bucles anidados (criterio C3) en todo el código del producto, no solo en el Actor.

Cuenta como un nivel cada `for` o `while` y cada generador de una comprensión, igual que el análisis de
la docente: `[x for fila in tabla for x in fila]` tiene dos niveles. Una función interna se mide aparte.
"""

import ast
import unittest

from test_codigo_muerto import project_files

LOOPS = (ast.For, ast.AsyncFor, ast.While)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def depth(node, level=0):
    """Nivel de bucles más profundo dentro de `node`, sin entrar en funciones ni clases internas."""
    deepest = level
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTIONS):
            continue
        inner = level + 1 if isinstance(child, LOOPS) else level
        if isinstance(child, COMPREHENSIONS):
            inner = level + len(child.generators)
        deepest = max(deepest, depth(child, inner))
    return deepest


class NestedLoopsTests(unittest.TestCase):
    def test_no_function_has_two_loop_levels(self):
        nested = []
        for path, text in project_files().items():
            if path.suffix != '.py':
                continue
            functions = [n for n in ast.walk(ast.parse(text)) if isinstance(n, FUNCTIONS[:2])]
            nested += [f'{path.name}:{f.lineno} {f.name}' for f in functions if depth(f) >= 2]
        self.assertEqual(nested, [], 'Funciones con dos o más niveles de bucle (C3).')

    def test_depth_counts_comprehension_generators_as_levels(self):
        code = ast.parse('def f(t):\n    for a in t:\n        x = [b for b in a]\n'
                         'def g(t):\n    return [x for fila in t for x in fila]\n'
                         'def h(t):\n    return [len(fila) for fila in t]\n')
        self.assertEqual([depth(f) for f in code.body], [2, 2, 1])


if __name__ == '__main__':
    unittest.main()
