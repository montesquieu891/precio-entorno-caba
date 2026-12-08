"""Caracterización del arranque en Vercel (`vercel_app`).

Fija lo que hace hoy cada instancia al arrancar: copia a /tmp las bases que todavía no están ahí, sin pisar
las que ya copió, y arma la aplicación sin documentación. Una búsqueda guardada vive en esa copia mientras
dure la instancia.
"""

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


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


if __name__ == '__main__':
    unittest.main()
