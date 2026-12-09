"""La única lectura del .env: el entorno gana, y el formato del archivo se entiende en un solo lugar."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from precio_entorno import ajustes


class AjustesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = Path(self.temp.name) / '.env'
        self.addCleanup(self.temp.cleanup)

    def test_reads_the_file_with_bom_export_and_quotes(self):
        self.env.write_text('\ufeffA=1\nexport B="dos"\n  C = \'tres\'  \n# D=no\nsuelta\n', encoding='utf-8')
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual([ajustes.variable(n, self.env) for n in 'ABCD'], ['1', 'dos', 'tres', ''])

    def test_the_environment_wins_so_ci_secrets_need_no_file(self):
        self.env.write_text('MAKE_API_TOKEN=del-archivo\n', encoding='utf-8')
        with patch.dict('os.environ', {'MAKE_API_TOKEN': ' del-entorno '}, clear=True):
            self.assertEqual(ajustes.variable('MAKE_API_TOKEN', self.env), 'del-entorno')
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(ajustes.variable('MAKE_API_TOKEN', Path(self.temp.name) / 'no-existe'), '')

    def test_the_last_line_wins_like_a_shell(self):
        self.env.write_text('A=viejo\nA=nuevo\n', encoding='utf-8')
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(ajustes.variable('A', self.env), 'nuevo')

    def test_guardar_replaces_the_previous_line_and_keeps_the_rest(self):
        self.env.write_text('A=1\nexport B=2\nC=3\n', encoding='utf-8')
        ajustes.guardar('B', 'nuevo', self.env)
        self.assertEqual(self.env.read_text(encoding='utf-8'), 'A=1\nC=3\nB=nuevo\n')
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(ajustes.variable('B', self.env), 'nuevo')


if __name__ == '__main__':
    unittest.main()
