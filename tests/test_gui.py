"""Testes de lógica de interface que não dependem de display Windows."""
import unittest
import tempfile
from pathlib import Path

from apollo_manager import __version__
from apollo_manager.gui import format_diagnostic, _local_date, needs_first_run


class GuiTests(unittest.TestCase):
    def test_version(self):
        self.assertRegex(__version__, r'^\d+\.\d+\.\d+$')

    def test_diagnostic_excludes_url_and_etag(self):
        report = format_diagnostic(
            version='5.19', destination=r'C:\Apollo\Atualiza',
            config_path=r'C:\ProgramData\ApolloUpdateManager\config.json',
            remote_origin='servidor', checked='19/10/2026 15:00',
            installed='19/10/2026 14:00', audit='19/10/2026 15:05',
            schedule='Ativado', last_run='OK',
        )
        self.assertIn(f'Apollo Update Manager {__version__}', report)
        self.assertIn('C:\\Apollo\\Atualiza', report)
        self.assertIn('Versão do pacote: 5.19', report)
        self.assertNotIn('ETag', report)
        self.assertNotIn('https://', report)

    def test_initial_wizard_only_on_new_config(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'config.json'
            self.assertTrue(needs_first_run(path))
            path.write_text('{}', encoding='utf-8')
            self.assertFalse(needs_first_run(path))

    def test_dates_empty_and_malformed(self):
        self.assertEqual(_local_date(''), '—')
        self.assertEqual(_local_date('invalido'), 'invalido')


if __name__ == '__main__':
    unittest.main()
