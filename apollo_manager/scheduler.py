"""Integração com o Agendador de Tarefas do Windows, sem dependências extras.

O agendamento roda no contexto interativo do usuário atual, sem privilégios elevados.
Não promete execução sem login; tal cenário exige implantação administrada específica.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

from .core import Settings, base_dir

TASK_NAME = "Apollo Update Manager"


def _ps_quote(value: str) -> str:
    """Quote estrito para literais PowerShell, evitando injeção por caminhos."""
    return "'" + str(value).replace("'", "''") + "'"


def _windows_only() -> None:
    if os.name != "nt":
        raise RuntimeError("O agendamento automático está disponível somente no Windows.")


def _powershell(script: str) -> str:
    _windows_only()
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + script
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Não foi possível acessar o Agendador do Windows: {exc}") from exc
    if proc.returncode:
        detail = (proc.stderr or proc.stdout or "erro desconhecido").strip()
        raise RuntimeError(f"Agendador do Windows: {detail[:1200]}")
    return proc.stdout.strip()


def _action(config_path: Path) -> tuple[str, str, str]:
    """Executável, argumentos e diretório. Usa caminho absoluto, sem depender do CWD."""
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        arguments = f"--agendado --config {_windows_arg(str(config_path.resolve()))}"
        return str(executable), arguments, str(executable.parent)
    project = Path(__file__).resolve().parent.parent
    script = project / "executar_agendado.py"
    if not script.is_file():
        raise RuntimeError(f"Arquivo de execução agendada não encontrado: {script}")
    python = Path(sys.executable).resolve()
    pythonw = python.with_name("pythonw.exe")
    if not pythonw.is_file():
        raise RuntimeError("Não foi encontrado pythonw.exe ao lado do Python atual. "
                           "Execute com o Python padrão do Windows (incluindo Tkinter).")
    arguments = f"{_windows_arg(str(script))} --config {_windows_arg(str(config_path.resolve()))}"
    return str(pythonw), arguments, str(project)


def _windows_arg(value: str) -> str:
    """Aspas de uma única linha para argumentos Windows (paths não terminam em \\)."""
    if '\n' in value or '\r' in value or '"' in value:
        raise ValueError("Caminho inválido para agendamento")
    return '"' + value + '"'


def install(config_path: Path | None = None) -> str:
    """Registra uma tarefa periódica sob o usuário atual (logon interativo)."""
    _windows_only()
    config = Path(config_path or base_dir() / "config.json").resolve()
    settings = Settings.load(config)
    settings.validate()
    if not settings.destino_exclusivo_confirmado:
        raise PermissionError("Confirme a pasta exclusiva para atualizações antes de agendar.")
    minutes = int(settings.intervalo_minutos)
    executable, arguments, cwd = _action(config)
    script = f"""
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks -ErrorAction Stop
$action = New-ScheduledTaskAction -Execute {_ps_quote(executable)} -Argument {_ps_quote(arguments)} -WorkingDirectory {_ps_quote(cwd)}
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes {minutes}) -RepetitionDuration (New-TimeSpan -Days 3650) -RandomDelay (New-TimeSpan -Minutes 2)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Write-Output 'AGENDAMENTO_ATIVADO'
"""
    result = _powershell(script)
    if "AGENDAMENTO_ATIVADO" not in result:
        raise RuntimeError("O Windows não confirmou a criação do agendamento.")
    return f"AGENDAMENTO_ATIVADO: a cada {minutes} minutos, na sessão do usuário atual"


def remove() -> str:
    script = f"""
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks -ErrorAction Stop
$task = Get-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -ErrorAction SilentlyContinue
if ($null -ne $task) {{ Unregister-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -Confirm:$false }}
Write-Output 'AGENDAMENTO_DESATIVADO'
"""
    result = _powershell(script)
    if "AGENDAMENTO_DESATIVADO" not in result:
        raise RuntimeError("O Windows não confirmou a remoção do agendamento.")
    return "AGENDAMENTO_DESATIVADO: tarefa removida do Windows"


def run_now() -> str:
    script = f"""
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks -ErrorAction Stop
Start-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -ErrorAction Stop
Write-Output 'AGENDAMENTO_DISPARADO'
"""
    result = _powershell(script)
    if "AGENDAMENTO_DISPARADO" not in result:
        raise RuntimeError("O Windows não confirmou o disparo da tarefa.")
    return "AGENDAMENTO_DISPARADO: solicitação enviada ao Windows; acompanhe o histórico"


def status() -> dict:
    script = f"""
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks -ErrorAction Stop
$task = Get-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -ErrorAction SilentlyContinue
if ($null -eq $task) {{
  [pscustomobject]@{{ instalado=$false }} | ConvertTo-Json -Compress
}} else {{
  $info = Get-ScheduledTaskInfo -TaskName {_ps_quote(TASK_NAME)} -ErrorAction Stop
  $next = if ($info.NextRunTime -eq [datetime]::MinValue) {{ '' }} else {{ $info.NextRunTime.ToString('o') }}
  $last = if ($info.LastRunTime -eq [datetime]::MinValue) {{ '' }} else {{ $info.LastRunTime.ToString('o') }}
  $firstAction = @($task.Actions)[0]
  [pscustomobject]@{{ instalado=$true; situacao=[string]$task.State; proxima=$next; ultima=$last; codigo=[int64]$info.LastTaskResult; executavel=[string]$firstAction.Execute; argumentos=[string]$firstAction.Arguments }} | ConvertTo-Json -Compress
}}
"""
    raw = _powershell(script)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Resposta inesperada do Windows: {raw[:300]}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("instalado"), bool):
        raise RuntimeError("Estado de agendamento inválido recebido do Windows")
    if data["instalado"]:
        exe = str(data.get("executavel") or "").strip(' "')
        arguments = str(data.get("argumentos") or "")
        if exe.lower().endswith(("\\pythonw.exe", "/pythonw.exe")) and "executar_agendado.py" in arguments:
            data["origem"] = "python_piloto"
        elif exe.lower().endswith(("\\apolloupdatemanager.exe", "/apolloupdatemanager.exe")) and "--agendado" in arguments:
            data["origem"] = "executavel"
        else:
            data["origem"] = "desconhecida"
        expected = str(Path(sys.executable).resolve()).lower() if getattr(sys, "frozen", False) else ""
        data["aponta_para_esta_instalacao"] = bool(expected and exe.lower() == expected and data["origem"] == "executavel")
    return data
