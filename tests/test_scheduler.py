import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from apollo_manager import scheduler
from apollo_manager.__main__ import _scheduled_run
from apollo_manager.core import Settings, UpdatesPaused, read_json


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'dados' / 'config.json'
        self.settings = Settings(destino=str(self.root / 'Apollo' / 'Atualiza'),
                                 intervalo_minutos=45,
                                 destino_exclusivo_confirmado=True)
        self.settings.save(self.config)

    def test_install_requires_exclusive_directory(self):
        self.settings.destino_exclusivo_confirmado = False
        self.settings.save(self.config)
        with patch.object(scheduler, '_windows_only'):
            with self.assertRaises(PermissionError):
                scheduler.install(self.config)

    def test_install_uses_user_session_and_no_concurrent_jobs(self):
        scripts = []
        def capture(script):
            scripts.append(script)
            return 'AGENDAMENTO_ATIVADO'
        with patch.object(scheduler, '_windows_only'), \
             patch.object(scheduler, '_action', return_value=(r'C:\Python\pythonw.exe',
                 r'"C:\Projetos\Apollo Update\executar_agendado.py" --config "C:\dados\config.json"',
                 r'C:\Projetos\Apollo Update')), \
             patch.object(scheduler, '_powershell', side_effect=capture):
            self.assertIn('45 minutos', scheduler.install(self.config))
        script = scripts[0]
        self.assertIn('RepetitionInterval (New-TimeSpan -Minutes 45)', script)
        self.assertIn('MultipleInstances IgnoreNew', script)
        self.assertIn('-LogonType Interactive', script)
        self.assertIn('-RunLevel Limited', script)
        self.assertIn('pythonw.exe', script)
        self.assertIn('-WorkingDirectory', script)

    def test_powershell_quote_blocks_string_injection(self):
        encoded = scheduler._ps_quote("C:\\projeto'; Remove-Item C:\\ -Recurse; '")
        self.assertEqual(encoded, "'C:\\projeto''; Remove-Item C:\\ -Recurse; '''")
        self.assertRaises(ValueError, scheduler._windows_arg, 'invalid"path')
        self.assertRaises(ValueError, scheduler._windows_arg, 'newline\npath')

    def test_status_parses_json(self):
        with patch.object(scheduler, '_powershell', return_value=json.dumps({
            'instalado': True, 'situacao': 'Ready', 'proxima': '2026-10-19T15:00:00',
            'ultima': '2026-10-19T14:00:00', 'codigo': 0})):
            info = scheduler.status()
        self.assertTrue(info['instalado'])
        self.assertEqual(info['codigo'], 0)

    def test_status_identifies_previous_python_task(self):
        payload = {"instalado": True, "situacao": "Ready", "proxima": "", "ultima": "", "codigo": 0,
                   "executavel": r"C:\Python311\pythonw.exe",
                   "argumentos": r'"C:\Projetos\executar_agendado.py" --config "C:\ProgramData\config.json"'}
        with patch.object(scheduler, '_powershell', return_value=json.dumps(payload)):
            info = scheduler.status()
        self.assertEqual(info['origem'], 'python_piloto')
        self.assertFalse(info['aponta_para_esta_instalacao'])

    def test_status_identifies_packaged_task(self):
        payload = {"instalado": True, "situacao": "Ready", "proxima": "", "ultima": "", "codigo": 0,
                   "executavel": r"C:\Program Files\ApolloUpdateManager\ApolloUpdateManager.exe",
                   "argumentos": r'--agendado --config "C:\ProgramData\config.json"'}
        with patch.object(scheduler, '_powershell', return_value=json.dumps(payload)):
            info = scheduler.status()
        self.assertEqual(info['origem'], 'executavel')
        self.assertFalse(info['aponta_para_esta_instalacao'])

    def test_status_does_not_trust_unrecognized_task(self):
        payload = {"instalado": True, "situacao": "Ready", "proxima": "", "ultima": "", "codigo": 0,
                   "executavel": "unknown.exe", "argumentos": "--agendado"}
        with patch.object(scheduler, '_powershell', return_value=json.dumps(payload)):
            self.assertEqual(scheduler.status()['origem'], 'desconhecida')

    def test_remove_and_run_now(self):
        with patch.object(scheduler, '_powershell', return_value='AGENDAMENTO_DESATIVADO'):
            self.assertIn('DESATIVADO', scheduler.remove())
        with patch.object(scheduler, '_powershell', return_value='AGENDAMENTO_DISPARADO'):
            self.assertIn('DISPARADO', scheduler.run_now())

    def test_scheduled_success_recorded_without_gui(self):
        with patch('apollo_manager.__main__.ApolloUpdater.run', return_value='SEM_ALTERACAO: pacote já preparado'):
            self.assertEqual(_scheduled_run(self.config), 0)
        data = read_json(self.config.parent / 'agendamento_ultimo.json')
        self.assertEqual(data['estado'], 'OK')
        self.assertIn('SEM_ALTERACAO', data['resultado'])

    def test_scheduled_failure_and_pause_are_recorded(self):
        with patch('apollo_manager.__main__.ApolloUpdater.run', side_effect=RuntimeError('falha simulada')):
            self.assertEqual(_scheduled_run(self.config), 1)
        self.assertEqual(read_json(self.config.parent / 'agendamento_ultimo.json')['estado'], 'ERRO')
        with patch('apollo_manager.__main__.ApolloUpdater.run', side_effect=UpdatesPaused('pausado pelo servidor')):
            self.assertEqual(_scheduled_run(self.config), 0)
        self.assertEqual(read_json(self.config.parent / 'agendamento_ultimo.json')['estado'], 'PAUSADO')

    def test_scheduled_competing_process_skips_without_error(self):
        with patch('apollo_manager.__main__.ApolloUpdater.run',
                   side_effect=RuntimeError('Outra execução do Apollo Update Manager já está em andamento.')):
            self.assertEqual(_scheduled_run(self.config), 0)
        self.assertEqual(read_json(self.config.parent / 'agendamento_ultimo.json')['estado'], 'OCUPADO')


if __name__ == '__main__':
    unittest.main()
