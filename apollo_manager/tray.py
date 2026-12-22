"""Bandeja do Windows: interface opcional, sem executar downloads automáticos.

O Agendador de Tarefas é independente deste processo. A inicialização no logon
usa a chave de inicialização HKCU/Run e não pede admin.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from .core import ApolloUpdater, ProcessLock, base_dir, read_json

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "ApolloUpdateManagerTray"
ICON_RELATIVE = Path("assets/icons/apollo_update_manager_icon_transparent.png")


def _windows_only() -> None:
    if os.name != 'nt':
        raise RuntimeError('A bandeja e a inicialização automática são exclusivas do Windows.')


def asset_path(filename: str = ICON_RELATIVE.name) -> Path:
    """Localiza assets tanto no projeto Python quanto no executável PyInstaller."""
    parent = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
    return parent / 'assets' / 'icons' / filename


def launch_command(mode: str, config_path: Path | None = None, tab: str | None = None) -> tuple[list[str], Path]:
    """Retorna comando sem shell e diretório de trabalho para GUI/bandeja."""
    if mode not in ('--gui', '--tray', '--verificar'):
        raise ValueError('Modo de execução inválido')
    config = Path(config_path or base_dir() / 'config.json').resolve()
    if getattr(sys, 'frozen', False):
        exe = Path(sys.executable).resolve()
        cmd = [str(exe), mode]
        cwd = exe.parent
    else:
        project = Path(__file__).resolve().parent.parent
        python = Path(sys.executable).resolve()
        pythonw = python.with_name('pythonw.exe')
        if os.name == 'nt':
            if not pythonw.is_file():
                raise RuntimeError('pythonw.exe não localizado. Instale Python para Windows com Tkinter.')
            python = pythonw
        cmd = [str(python), '-m', 'apollo_manager', mode]
        cwd = project
    cmd += ['--config', str(config)]
    if tab and mode == '--gui':
        if tab not in ('status', 'configuracoes', 'automacao', 'historico'):
            raise ValueError('Aba desconhecida')
        cmd += ['--aba', tab]
    return cmd, cwd


def launch(mode: str, config_path: Path | None = None, tab: str | None = None) -> None:
    _windows_only()
    if mode == '--tray' and not getattr(sys, 'frozen', False):
        try:
            import pystray  # noqa: F401: testar dependência antes de iniciar processo oculto
        except ImportError as exc:
            raise RuntimeError('Bandeja não disponível: execute py -m pip install -r requirements.txt') from exc
    cmd, cwd = launch_command(mode, config_path, tab)
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    subprocess.Popen(cmd, cwd=str(cwd), creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)


def startup_command(config_path: Path | None = None) -> str:
    cmd, _ = launch_command('--tray', config_path)
    return subprocess.list2cmdline(cmd)


def startup_status(config_path: Path | None = None) -> dict:
    _windows_only()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            current, kind = winreg.QueryValueEx(key, RUN_VALUE)
    except FileNotFoundError:
        return {'ativo': False, 'atual': False, 'comando': ''}
    expected = startup_command(config_path)
    return {'ativo': bool(current), 'atual': kind == winreg.REG_SZ and current == expected,
            'comando': current}


def enable_startup(config_path: Path | None = None) -> str:
    _windows_only()
    import winreg
    command = startup_command(config_path)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, command)
    return 'BANDEJA_INICIALIZACAO_ATIVADA: o ícone iniciará no próximo login deste usuário'


def disable_startup() -> str:
    _windows_only()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_VALUE)
    except FileNotFoundError:
        pass
    return 'BANDEJA_INICIALIZACAO_DESATIVADA: atalho de inicialização removido'


def tray_status(updater: ApolloUpdater) -> str:
    """Lê apenas estado local; nenhuma chamada à internet em atualizações de menu."""
    try:
        state = updater.state()
        last = state.get('ultimo_sucesso') or {}
        version = (last.get('remoto') or {}).get('versao') or '—'
        run = read_json(updater.data_dir / 'agendamento_ultimo.json')
        if run.get('estado') == 'ERRO':
            return f'Última tarefa falhou • v{version}'
        if last:
            return f'Pacote preparado • v{version}'
        return 'Nenhum pacote preparado'
    except (OSError, ValueError, TypeError):
        return 'Estado indisponível'


class TrayApp:
    def __init__(self, config_path: Path | None = None):
        self.config_path = Path(config_path or base_dir() / 'config.json').resolve()
        self.updater = ApolloUpdater(self.config_path)
        self.icon = None
        self.stopped = threading.Event()
        self.checking = threading.Lock()

    def _notify(self, message: str, title: str = 'Apollo Update Manager') -> None:
        icon = self.icon
        if icon is not None:
            try:
                if icon.HAS_NOTIFICATION:
                    icon.notify(message[:180], title)
            except Exception:
                pass

    def _check(self, _icon=None, _item=None):
        if not self.checking.acquire(blocking=False):
            self._notify('Já existe uma verificação solicitada pela bandeja.')
            return

        def work():
            try:
                result = ApolloUpdater(self.config_path).run(check_only=True)
                if result.startswith('SEM_ALTERACAO'):
                    self._notify('O pacote local já está atualizado.')
                else:
                    self._notify(f'Resultado da verificação: {result[:120]}')
            except Exception as exc:
                self._notify(f'Não foi possível verificar: {str(exc)[:120]}')
            finally:
                self.checking.release()
                try:
                    if self.icon is not None:
                        self.icon.update_menu()
                except Exception:
                    pass
        threading.Thread(target=work, name='verificacao-tray', daemon=True).start()

    def _open(self, tab: str):
        try:
            launch('--gui', self.config_path, tab)
        except Exception as exc:
            self._notify(str(exc)[:150], 'Falha ao abrir interface')

    def _refresh_loop(self):
        while not self.stopped.wait(2):
            try:
                if (self.updater.data_dir / 'aum_swap.request').exists():
                    (self.updater.data_dir / 'aum_swap.tray').write_text('1', encoding='utf-8')
                    self.stop()
                    return
                if self.icon is not None:
                    self.icon.title = 'Apollo Update Manager — ' + tray_status(self.updater)
                    self.icon.update_menu()
            except Exception:
                pass

    def stop(self, icon=None, _item=None):
        self.stopped.set()
        if icon is not None:
            icon.stop()
        elif self.icon is not None:
            self.icon.stop()

    def run(self):
        _windows_only()
        try:
            import pystray
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError('Instale as dependências: py -m pip install -r requirements.txt') from exc
        path = asset_path()
        if not path.is_file():
            raise FileNotFoundError(f'Ícone não encontrado: {path}. Extraia o Kit de Ícones.')
        with ProcessLock(self.config_path.parent / 'tray.lock'):
            menu = pystray.Menu(
                pystray.MenuItem(lambda _: tray_status(self.updater), None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Abrir gerenciador', lambda icon, item: self._open('status'), default=True),
                pystray.MenuItem('Verificar atualizações (sem baixar)', self._check),
                pystray.MenuItem('Visualizar histórico', lambda icon, item: self._open('historico')),
                pystray.MenuItem('Configurações', lambda icon, item: self._open('configuracoes')),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Sair da bandeja (não desativa atualizações)', self.stop),
            )
            self.icon = pystray.Icon('ApolloUpdateManager', Image.open(path).convert('RGBA'),
                                     'Apollo Update Manager — ' + tray_status(self.updater), menu)
            threading.Thread(target=self._refresh_loop, name='tray-refresh', daemon=True).start()
            try:
                self.icon.run()
            finally:
                self.stopped.set()


def main(config_path: Path | None = None) -> None:
    TrayApp(config_path).run()
