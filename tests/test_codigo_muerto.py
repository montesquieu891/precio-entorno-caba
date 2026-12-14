"""Sin código muerto (criterio C8): toda función o clase de primer nivel se usa en el producto.

Una función que solo llaman las pruebas o un cuaderno también cuenta como muerta, igual que en el
análisis de la docente: el producto no la necesita. Busca el nombre en el código del proyecto
(Python, web y scripts), no en `tests/` ni en `notebooks/`.
"""

import ast
import re
import subprocess
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ('*.py', '*.js', '*.html', '*.cmd', '*.yml')
CHECKED = ('actores', 'entrenamiento', 'precio_entorno', 'scripts', 'app.py')
JS_FUNCTION = re.compile(r'^(?:async\s+)?function\s+(\w+)|^const\s+(\w+)\s*=\s*(?:\([^)]*\)|\w+)\s*=>', re.M)
# Las líneas import/export de los módulos de la web nombran cada función compartida: no cuentan como uso.
JS_MODULE_LINE = re.compile(r'^(?:import|export)\s+\{[^}]*\}.*$', re.M)


def project_files():
    """Archivos del proyecto registrados en Git, sin pruebas, cuadernos ni herramientas de terceros."""
    listed = subprocess.run(['git', 'ls-files', *CODE], cwd=ROOT, capture_output=True, text=True, check=True)
    paths = [ROOT / name for name in listed.stdout.split()]
    return {p: p.read_text(encoding='utf-8', errors='replace') for p in paths
            if p.exists() and p.relative_to(ROOT).parts[0] not in ('tests', 'notebooks', '.agents')}


def words(files):
    """Cuántas veces aparece cada identificador en el código: nombres de Python (no texto) y palabras de la web."""
    found = Counter()
    for path, text in files.items():
        if path.suffix != '.py':
            found.update(re.findall(r'\w+', text))
            continue
        nodes = list(ast.walk(ast.parse(text)))
        found.update(n.id for n in nodes if isinstance(n, ast.Name))
        found.update(n.attr for n in nodes if isinstance(n, ast.Attribute))
        found.update(a.name for n in nodes if isinstance(n, ast.ImportFrom) for a in n.names)
        found.update(n.name for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    return found


class DeadCodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = project_files()
        cls.words = words(cls.files)

    def test_every_python_function_and_class_is_used(self):
        dead = []
        for path, text in self.files.items():
            if path.suffix != '.py' or not path.relative_to(ROOT).as_posix().startswith(CHECKED):
                continue
            names = [n.name for n in ast.parse(text).body
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
            dead += [f'{path.relative_to(ROOT).as_posix()}:{name}' for name in names
                     if name != 'main' and self.words[name] <= 1]
        self.assertEqual(dead, [])

    def test_every_web_function_is_used(self):
        web_files = {p: JS_MODULE_LINE.sub('', t) for p, t in self.files.items()
                     if p.relative_to(ROOT).parts[0] == 'web'}
        web = words(web_files)
        modules = [t for p, t in web_files.items() if p.suffix == '.js']
        self.assertGreater(len(modules), 1, 'No se encontraron los módulos de web/js.')
        names = [a or b for text in modules for a, b in JS_FUNCTION.findall(text)]
        self.assertEqual([n for n in names if web[n] <= 1], [])


if __name__ == '__main__':
    unittest.main()
