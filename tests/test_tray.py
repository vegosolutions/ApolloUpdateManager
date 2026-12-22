"""Testa comandos, caminhos e startup sem exigir Windows ou display."""
from __future__ import annotations

import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from apollo_manager import tray


class TrayTests(unittest.TestCase):
    def test_asset_in_project(self):
        self.assertTrue(tray.asset_path().is_file())
        self.assertTrue(tray.asset_path('apollo_update_manager_icon.ico').is_file())

    def test_valid_gui_tab(self):
        cmd, cwd = tray.launch_command('--gui', Path(tempfile.gettempdir()) / 'config.json', 'historico')
        self.assertIn('--gui', cmd)
        self.assertIn('--aba', cmd)
        self.assertEqual(cmd[-1], 'historico')
        self.assertTrue(cwd.exists())

    def test_invalid_tab_is_rejected(self):
        with self.assertRaises(ValueError):
            tray.launch_command('--gui', Path('config.json'), 'outra')

    def test_invalid_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            tray.launch_command('--restaurar', Path('config.json'))

    def test_startup_uses_tray_not_update(self):
        command = tray.startup_command(Path(tempfile.gettempdir()) / 'x y.json')
        self.assertIn('--tray', command)
        self.assertNotIn('--agendado', command)
        self.assertNotIn('--atualizar', command)
        self.assertIn('x y.json', command)

    def test_windows_is_required_for_startup(self):
        if os.name != 'nt':
            with self.assertRaises(RuntimeError):
                tray.startup_status()

    def test_startup_windows_registry_roundtrip_mock(self):
        fake = types.SimpleNamespace()
        fake.HKEY_CURRENT_USER = object()
        fake.KEY_READ = 1
        fake.KEY_SET_VALUE = 2
        fake.REG_SZ = 1
        values = {}
        class Key:
            def __enter__(self): return self
            def __exit__(self, *_): pass
        def get(_key, name):
            if name not in values:
                raise FileNotFoundError(name)
            return values[name], fake.REG_SZ
        def delete(_key, name):
            if name not in values:
                raise FileNotFoundError(name)
            del values[name]
        fake.OpenKey = lambda *_: Key()
        fake.CreateKeyEx = lambda *_: Key()
        fake.QueryValueEx = get
        fake.SetValueEx = lambda key, name, reserved, kind, value: values.__setitem__(name, value)
        fake.DeleteValue = delete
        config = Path(tempfile.gettempdir()) / 'apollo-config.json'
        with mock.patch.object(tray, '_windows_only', return_value=None), mock.patch.dict('sys.modules', {'winreg': fake}):
            self.assertFalse(tray.startup_status(config)['ativo'])
            self.assertIn('ATIVADA', tray.enable_startup(config))
            self.assertTrue(tray.startup_status(config)['atual'])
            self.assertIn('DESATIVADA', tray.disable_startup())
            self.assertFalse(tray.startup_status(config)['ativo'])

    def test_local_tray_status_without_download(self):
        class Manager:
            data_dir = Path(tempfile.gettempdir()) / 'apollo-test-tray-nonexisting'
            def state(self):
                return {'ultimo_sucesso': {'remoto': {'versao': '5.19'}}}
        self.assertIn('v5.19', tray.tray_status(Manager()))


if __name__ == '__main__':
    unittest.main()

class TrayMenuTests(unittest.TestCase):
    def test_tray_menu_boots_with_fake_backend(self):
        import sys
        import types
        class FakeMenuItem:
            def __init__(self, title, action, **kwargs):
                self.title, self.action = title, action
        class FakeMenu:
            SEPARATOR = object()
            def __init__(self, *items):
                self.items = items
        class FakeIcon:
            HAS_NOTIFICATION = False
            def __init__(self, identifier, img, title, menu):
                self.identifier, self.image, self.title, self.menu = identifier, img, title, menu
            def run(self):
                labels = [item.title for item in self.menu.items if isinstance(item, FakeMenuItem) and isinstance(item.title, str)]
                assert 'Abrir gerenciador' in labels
                assert 'Verificar atualizações (sem baixar)' in labels
                assert 'Visualizar histórico' in labels
                assert 'Configurações' in labels
                assert any('Sair' in label for label in labels)
            def update_menu(self):
                pass
            def stop(self):
                pass
        fake = types.SimpleNamespace(Menu=FakeMenu, MenuItem=FakeMenuItem, Icon=FakeIcon)
        with tempfile.TemporaryDirectory() as tmp:
            # Evita depender de APIs da bandeja em um host que não seja Windows.
            with mock.patch.object(tray, '_windows_only'), mock.patch.dict(sys.modules, {'pystray': fake}):
                from apollo_manager.core import Settings
                config = Path(tmp) / 'config.json'
                Settings(destino=str(Path(tmp) / 'Apollo' / 'Atualiza')).save(config)
                app = tray.TrayApp(config)
                app.run()
                self.assertTrue(app.stopped.is_set())
