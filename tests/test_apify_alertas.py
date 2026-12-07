"""Archivos que se suben al Actor de alertas, sin red."""

import unittest

from precio_entorno import apify_alertas


class SourceFilesTests(unittest.TestCase):
    def test_uploads_exactly_the_modules_the_dockerfile_copies(self):
        names = [f['name'] for f in apify_alertas.source_files()]
        self.assertIn('precio_entorno/actor_main.py', names)
        self.assertIn('precio_entorno/actor_alertas.py', names)
        self.assertIn('.actor/Dockerfile', names)
        self.assertEqual(len(names), len(set(names)))
        # Nada de datos, secretos ni módulos de entrenamiento.
        for name in names:
            self.assertFalse(name.startswith('data/') or name.endswith('.env') or 'modelo' in name, name)


if __name__ == '__main__':
    unittest.main()
