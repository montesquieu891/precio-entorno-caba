"""Caracterización del arranque en Vercel (`vercel_app`).

Fija lo que hace hoy cada instancia al arrancar: copia a /tmp las bases que todavía no están ahí, sin pisar
las que ya copió, y arma la aplicación sin documentación y con las búsquedas guardadas en el navegador
(TECH-DEBT D5): la copia de la instancia no guarda búsquedas de nadie.
"""

import importlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from precio_entorno.store import Store


def importar_vercel_app(tmp):
    """Importa el módulo como en Vercel, con /tmp apuntado a `tmp` y sin copiar las bases reales del equipo."""
    with patch.dict(os.environ, {'PRECIO_ENTORNO_TMP': str(tmp)}), patch('shutil.copyfile') as copia:
        sys.modules.pop('precio_entorno.vercel_app', None)
        modulo = importlib.import_module('precio_entorno.vercel_app')
        mplconfig = os.environ.get('MPLCONFIGDIR')
    sys.modules.pop('precio_entorno.vercel_app', None)
    return modulo, copia, mplconfig


class WritableBasesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.modulo = importar_vercel_app(self.dir / 'importacion')[0]
        self.origen = self.dir / 'local'
        self.origen.mkdir()

    def test_copia_las_bases_que_faltan_y_devuelve_la_de_venta(self):
        (self.origen / 'real.sqlite3').write_bytes(b'venta')
        (self.origen / 'real-alquiler.sqlite3').write_bytes(b'alquiler')
        destino = self.dir / 'tmp' / 'precio-entorno'
        ruta = self.modulo.writable_bases(source=self.origen, target=destino)
        self.assertEqual(ruta, destino / 'real.sqlite3')
        self.assertEqual((destino / 'real.sqlite3').read_bytes(), b'venta')
        self.assertEqual((destino / 'real-alquiler.sqlite3').read_bytes(), b'alquiler')

    def test_no_pisa_una_copia_que_ya_existe(self):
        (self.origen / 'real.sqlite3').write_bytes(b'nueva')
        destino = self.dir / 'tmp'
        destino.mkdir()
        (destino / 'real.sqlite3').write_bytes(b'con busquedas de la instancia')
        self.modulo.writable_bases(source=self.origen, target=destino)
        self.assertEqual((destino / 'real.sqlite3').read_bytes(), b'con busquedas de la instancia')

    def test_sin_bases_de_origen_no_copia_nada_pero_igual_devuelve_la_ruta(self):
        destino = self.dir / 'vacio'
        ruta = self.modulo.writable_bases(source=self.origen, target=destino)
        self.assertEqual((ruta, list(destino.iterdir())), (destino / 'real.sqlite3', []))


class PaqueteTests(unittest.TestCase):
    def test_el_paquete_no_lleva_las_busquedas_de_quien_despliega(self):
        preparar = cargar_preparar()
        with tempfile.TemporaryDirectory() as temp:
            origen, salida = Path(temp) / 'repo', Path(temp) / 'paquete'
            for name in preparar.BASES:
                store = Store(origen / 'data/local' / name)
                store.ingest([{'id': 'a', 'neighborhood': 'Caballito', 'price': 100_000, 'covered_area': 45,
                               'rooms': 2, 'captured_at': '2026-12-01T12:00:00+00:00'}])
                store.save_search('Caballito', 150_000, 40, 2)
            with patch.object(preparar, 'ROOT', origen), patch.object(preparar, 'DATA', {}):
                preparar.copy_data(salida)
            for name in preparar.BASES:
                copia = Store(salida / 'data/local' / name)
                self.assertEqual((len(copia.listings()), copia.searches(), copia.alerts()), (1, [], []))


def cargar_preparar():
    spec = importlib.util.spec_from_file_location('preparar_vercel', ROOT / 'scripts/preparar_vercel.py')
    preparar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preparar)
    return preparar


class ModulosDeLaWebTests(unittest.TestCase):
    """Vercel recibe solo los módulos que alcanza la web: los análisis del capstone quedan en el repositorio."""

    def setUp(self):
        self.preparar = cargar_preparar()
        self.archivos = {p.relative_to(ROOT).as_posix() for p in self.preparar.web_modules()}

    def test_lleva_la_entrada_sus_paquetes_y_lo_que_importan_las_rutas(self):
        for archivo in ('precio_entorno/vercel_app.py', 'precio_entorno/__init__.py', 'precio_entorno/store.py',
                        'precio_entorno/servidor/__init__.py', 'precio_entorno/servidor/rutas/__init__.py',
                        'precio_entorno/servidor/rutas/barrios.py', 'precio_entorno/ubicacion.py'):
            self.assertIn(archivo, self.archivos)

    def test_deja_afuera_el_analisis_make_apify_y_streamlit(self):
        for archivo in ('precio_entorno/eda_avisos.py', 'precio_entorno/anova_barrios.py',
                        'precio_entorno/auditoria_estadistica.py', 'precio_entorno/make_escenarios.py',
                        'precio_entorno/apify_analytics.py', 'precio_entorno/panel/importar.py'):
            self.assertNotIn(archivo, self.archivos)

    def test_la_web_arranca_solo_con_esos_modulos_y_sin_matplotlib(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            for archivo in self.archivos:
                destino = Path(temp) / 'paquete' / archivo
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes((ROOT / archivo).read_bytes())
            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
            env['PRECIO_ENTORNO_TMP'] = str(Path(temp) / 'tmp')
            codigo = ('import sys, precio_entorno.vercel_app as v; '
                      'print(v.__file__); print("matplotlib" in sys.modules)')
            hecho = subprocess.run([sys.executable, '-c', codigo], cwd=Path(temp) / 'paquete', env=env,
                                   capture_output=True, text=True)
            self.assertEqual(hecho.returncode, 0, hecho.stderr[-600:])
            archivo, matplotlib = hecho.stdout.strip().splitlines()[-2:]
            self.assertTrue(Path(archivo).resolve().is_relative_to(Path(temp).resolve()))
            self.assertEqual(matplotlib, 'False')


class ArranqueTests(unittest.TestCase):
    def test_la_app_publicada_no_sirve_documentacion_y_responde_estado(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp) / 'precio-entorno'
            modulo, _, mplconfig = importar_vercel_app(tmp)
            self.assertEqual(mplconfig, str(tmp / 'matplotlib'))
            cliente = TestClient(modulo.app)
            self.assertEqual(cliente.get('/api/docs').status_code, 404)
            self.assertEqual(cliente.get('/api/openapi.json').status_code, 404)
            self.assertEqual(cliente.get('/api/estado').status_code, 200)
            self.assertTrue((tmp / 'demo.sqlite3').exists())


ROOT = Path(__file__).resolve().parents[1]

# Lo que carga la web al arrancar y la lista de dependencias de Vercel (scripts/preparar_vercel.py) son dos
# listas que tienen que coincidir. Se compara en un proceso aparte, contra un sys.modules limpio.
# Un módulo es de terceros si no es de la biblioteca estándar: ni por nombre (`stdlib_module_names` no incluye
# internos como `_sysconfigdata__linux_x86_64-linux-gnu`, que Linux carga) ni por la carpeta de donde se cargó.
IMPORTED = '''
import json, sys, sysconfig
from pathlib import Path
before = set(sys.modules)
import precio_entorno.vercel_app
std = {Path(sysconfig.get_paths()[k]).resolve() for k in ('stdlib', 'platstdlib')}
site = {Path(sysconfig.get_paths()[k]).resolve() for k in ('purelib', 'platlib')}
def standard(name):
    if name in sys.stdlib_module_names:
        return True
    file = getattr(sys.modules.get(name), '__file__', None)
    if not file:
        return False
    path = Path(file).resolve()
    return any(path.is_relative_to(s) for s in std) and not any(path.is_relative_to(s) for s in site)
print(json.dumps(sorted({m for m in {n.split('.')[0] for n in set(sys.modules) - before} if not standard(m)})))
'''


# Importaciones opcionales de paquetes ya permitidos (dentro de un try): si faltan en Vercel no rompen nada.
# Pillow (de matplotlib) prueba defusedxml y cffi; rich (opcional de httpx) prueba attr; zoneinfo busca tzdata.
OPTIONAL_IMPORTS = ('attr', 'cffi', 'defusedxml', 'tzdata')


def distributions_with_requirements(names):
    """Las distribuciones declaradas, sus extras opcionales y todo lo que requieren de forma obligatoria.

    FastAPI y httpx cargan algunos paquetes opcionales (orjson, rich…) solo si están instalados: en Vercel su
    ausencia no rompe nada, así que se aceptan, pero solo los extras de las cuatro declaradas. Seguir extras en
    todos los niveles deja pasar casi cualquier cosa (pandas, por ejemplo)."""
    from importlib.metadata import PackageNotFoundError, distribution
    from packaging.requirements import Requirement
    declared = {n.lower().replace('_', '-') for n in names}
    pending, seen = list(declared), set()
    while pending:
        name = pending.pop().lower().replace('_', '-')
        if name in seen:
            continue
        seen.add(name)
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        extras = [''] + ((dist.metadata.get_all('Provides-Extra') or []) if name in declared else [])
        for line in dist.requires or []:
            req = Requirement(line)
            if req.marker is None or any(req.marker.evaluate({'extra': extra}) for extra in extras):
                pending.append(req.name)
    return seen


class DependenciasDeVercelTests(unittest.TestCase):
    def test_todo_lo_que_carga_la_web_al_arrancar_esta_declarado_para_vercel(self):
        import json
        import re
        import subprocess
        from importlib.metadata import packages_distributions
        declared = re.search(r'dependencies = \[(.*?)\]', (ROOT / 'scripts/preparar_vercel.py').read_text(
            encoding='utf-8')).group(1)
        allowed = distributions_with_requirements(re.findall(r'"([A-Za-z0-9_.-]+)', declared))
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, 'PRECIO_ENTORNO_TMP': tmp}
            done = subprocess.run([sys.executable, '-c', IMPORTED], cwd=ROOT, env=env, capture_output=True,
                                  text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        owners = packages_distributions()
        loaded = {module: {d.lower().replace('_', '-') for d in owners.get(module, [module])}
                  for module in json.loads(done.stdout.strip().splitlines()[-1])}
        missing = sorted(module for module, dists in loaded.items()
                         if module not in ('precio_entorno', 'actores') + OPTIONAL_IMPORTS and not dists & allowed)
        self.assertEqual(missing, [], 'La web carga paquetes que Vercel no instala: sumalos a PYPROJECT en '
                                      'scripts/preparar_vercel.py o importalos dentro de la función que los usa.')


if __name__ == '__main__':
    unittest.main()
