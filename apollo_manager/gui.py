"""Interface Windows compacta em Tkinter/ttk; operações demoradas usam threads.

A interface é apenas uma camada de operação: a atualização agendada não depende dela.
"""
from __future__ import annotations

import datetime as dt
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__, scheduler, tray
from .core import ApolloUpdater, Settings, read_json


def _local_date(value: str) -> str:
    if not value:
        return "—"
    try:
        return dt.datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y %H:%M")
    except (ValueError, TypeError, OverflowError):
        return str(value)


def format_diagnostic(*, version: str, destination: str, config_path: str,
                      remote_origin: str, checked: str, installed: str,
                      audit: str, schedule: str, last_run: str) -> str:
    """Gera diagnóstico seguro para o suporte, sem incluir URLs, tokens ou ETag.

    Os caminhos locais são exibidos porque ajudam a resolver problemas de permissão.
    Usuário deve revisar antes de enviar a terceiros.
    """
    items = [
        ("Aplicativo", f"Apollo Update Manager {__version__}"),
        ("Versão do pacote", version),
        ("Pasta do Apollo", destination),
        ("Arquivo de configuração", config_path),
        ("Origem da URL", remote_origin),
        ("Última verificação", checked),
        ("Última publicação", installed),
        ("Auditoria", audit),
        ("Agendamento", schedule),
        ("Última execução automática", last_run),
    ]
    return "\n".join(f"{name}: {value or '—'}" for name, value in items)


def needs_first_run(config_path: Path | None = None) -> bool:
    """Só exibe configuração inicial quando não havia JSON anterior."""
    from .core import base_dir
    return not Path(config_path or base_dir() / 'config.json').exists()


class Window:
    def __init__(self, config_path: Path | None = None, initial_tab: str = "status"):
        # Não interromper piloto existente nem substituir as configurações do usuário.
        self.first_install = needs_first_run(config_path)
        self.app = ApolloUpdater(config_path)
        self.root = tk.Tk()
        self.root.title(f"Apollo Update Manager • v{__version__}")
        self.root.minsize(700, 580)
        self.root.geometry("780x700")
        self._set_window_icon()
        self.busy = False
        self.queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.status = tk.StringVar(value="Pronto para verificar atualizações")
        self.version = tk.StringVar(value="—")
        self.last_check = tk.StringVar(value="—")
        self.last_install = tk.StringVar(value="—")
        self.remote_etag = tk.StringVar(value="—")
        self.origin = tk.StringVar(value="—")
        self.audit_status = tk.StringVar(value="—")
        self.backup_version = tk.StringVar(value="—")
        self.aum_remote = tk.StringVar(value="—")
        self.progress_label = tk.StringVar(value="Sem atividade")
        self.dest_var = tk.StringVar()
        self.remote_var = tk.StringVar()
        self.fallback_var = tk.StringVar()
        self.interval_var = tk.StringVar()
        self.exclusive_var = tk.BooleanVar()
        self.schedule_state = tk.StringVar(value="Consultando Agendador do Windows...")
        self.schedule_next = tk.StringVar(value="—")
        self.schedule_last = tk.StringVar(value="—")
        self.schedule_result = tk.StringVar(value="Nenhuma execução automática registrada")
        self.schedule_source = tk.StringVar(value="Consultando origem do agendamento...")
        self.tray_autostart = tk.StringVar(value="Consultando inicialização da bandeja...")
        self._build()
        self._select_tab(initial_tab)
        self._reload_settings()
        self._refresh_tray_state()
        self._refresh_state()
        self.root.after(130, self._poll)
        self._refresh_schedule_async()
        if self.first_install:
            self.root.after(400, self._first_run_wizard)
        elif self.app.settings.url_config_remota:
            self._sync_remote_async()

    def _sync_remote_async(self):
        def worker():
            try:
                ApolloUpdater(self.app.config_path).resolve_source()
            except Exception:
                pass  # A consulta opcional não impede a abertura da interface.
            finally:
                self.queue.put(("fallback_sync", None))
        threading.Thread(target=worker, daemon=True).start()

    def _sync_fallback_display(self):
        try:
            saved = Settings.load(self.app.config_path)
            if self.fallback_var.get() == self.app.settings.url_fallback:
                self.fallback_var.set(saved.url_fallback)
            self.app.settings.url_fallback = saved.url_fallback
        except (OSError, ValueError):
            pass

    def _set_window_icon(self):
        try:
            from PIL import Image, ImageTk
            path = tray.asset_path()
            if path.is_file():
                image = Image.open(path).convert('RGBA').resize((64, 64), Image.Resampling.LANCZOS)
                self._window_icon = ImageTk.PhotoImage(image, master=self.root)
                self.root.iconphoto(True, self._window_icon)
        except (ImportError, OSError, ValueError):
            pass  # Não impedir abertura quando o asset não estiver disponível.

    def _select_tab(self, name: str):
        tabs = {"status": 0, "configuracoes": 1, "automacao": 2, "historico": 3}
        self.notebook.select(tabs.get(name, 0))
        if name == 'historico':
            self._refresh_logs()

    def _refresh_tray_state(self):
        try:
            state = tray.startup_status(self.app.config_path)
            if not state['ativo']:
                self.tray_autostart.set('Desativado para este usuário do Windows')
            elif state['atual']:
                self.tray_autostart.set('Ativo — inicia no próximo login do Windows')
            else:
                self.tray_autostart.set('Ativo com caminho anterior — reative para corrigir')
        except Exception as exc:
            self.tray_autostart.set(f'Não disponível: {str(exc)[:100]}')

    def _tray_command(self, kind: str):
        try:
            if kind == 'start':
                tray.launch('--tray', self.app.config_path)
                self.status.set('Bandeja solicitada. Procure o ícone próximo ao relógio do Windows.')
            elif kind == 'enable':
                tray.enable_startup(self.app.config_path)
                self.status.set('Bandeja configurada para iniciar ao entrar no Windows.')
            elif kind == 'disable':
                tray.disable_startup()
                self.status.set('Inicialização da bandeja desativada; agendamento mantido.')
            self._refresh_tray_state()
        except Exception as exc:
            messagebox.showerror('Bandeja do Windows', str(exc))

    def _build(self):
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Muted.TLabel", foreground="#626a73", font=("Segoe UI", 9))
        style.configure("Important.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("TButton", padding=(10, 5))
        style.configure("TNotebook.Tab", padding=(13, 7))

        outer = ttk.Frame(self.root, padding=(17, 14, 17, 12))
        outer.pack(fill="both", expand=True)
        heading = ttk.Frame(outer)
        heading.pack(fill="x", pady=(0, 12))
        ttk.Label(heading, text="Apollo Update Manager", style="Title.TLabel").pack(side="left")
        ttk.Label(heading, text=f"Versão {__version__}", style="Muted.TLabel").pack(side="right", pady=(7, 0))
        ttk.Label(outer, text="Atualizações locais com download direto do fornecedor — sem transferir ZIP pela VPN.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        notebook = ttk.Notebook(outer)
        self.notebook = notebook
        notebook.pack(fill="both", expand=True)
        status_tab = ttk.Frame(notebook, padding=(12, 12))
        config_tab = ttk.Frame(notebook, padding=(12, 10))
        automation_tab = ttk.Frame(notebook, padding=(12, 12))
        logs_tab = ttk.Frame(notebook, padding=(12, 10))
        for tab, name in ((status_tab, "Status"), (config_tab, "Configurações"),
                          (automation_tab, "Automação"), (logs_tab, "Histórico")):
            notebook.add(tab, text=name)

        status_box = ttk.LabelFrame(status_tab, text="Situação atual", padding=(12, 9))
        status_box.pack(fill="x")
        ttk.Label(status_box, textvariable=self.status, style="Important.TLabel", wraplength=660).pack(anchor="w")
        ttk.Label(status_box, textvariable=self.progress_label, style="Muted.TLabel").pack(anchor="w", pady=(7, 1))
        self.progress_bar = ttk.Progressbar(status_box, mode="determinate", maximum=100)
        self.progress_bar.pack(fill="x", pady=(3, 3))

        details = ttk.LabelFrame(status_tab, text="Informações da atualização", padding=(12, 8))
        details.pack(fill="x", pady=(12, 10))
        details.columnconfigure(1, weight=1)
        details.columnconfigure(3, weight=1)
        info = [
            ("Versão preparada", self.version, "Última publicação", self.last_install),
            ("Última verificação", self.last_check, "Origem do endereço", self.origin),
            ("Última auditoria", self.audit_status, "Backup disponível", self.backup_version),
            ("ETag consultado", self.remote_etag, "", None),
            ("Versão AUM no servidor", self.aum_remote, "", None),
        ]
        for index, (left_label, left_value, right_label, right_value) in enumerate(info):
            ttk.Label(details, text=left_label, style="Muted.TLabel").grid(
                row=index, column=0, sticky="w", padx=(0, 8), pady=6)
            ttk.Label(details, textvariable=left_value, wraplength=220).grid(
                row=index, column=1, sticky="w", padx=(0, 15), pady=6)
            if right_value is not None:
                ttk.Label(details, text=right_label, style="Muted.TLabel").grid(
                    row=index, column=2, sticky="w", padx=(0, 8), pady=6)
                ttk.Label(details, textvariable=right_value, wraplength=210).grid(
                    row=index, column=3, sticky="w", pady=6)

        actions = ttk.Frame(status_tab)
        actions.pack(fill="x")
        self.check_button = ttk.Button(actions, text="Verificar agora", command=lambda: self._start("check"))
        self.check_button.pack(side="left", padx=(0, 6))
        self.update_button = ttk.Button(actions, text="Baixar e preparar", command=lambda: self._start("update"))
        self.update_button.pack(side="left", padx=(0, 6))
        self.audit_button = ttk.Button(actions, text="Auditar arquivos", command=lambda: self._start("audit"))
        self.audit_button.pack(side="left", padx=(0, 6))
        self.rollback_button = ttk.Button(actions, text="Restaurar backup", command=self._confirm_rollback)
        self.rollback_button.pack(side="left")
        self.aum_button = ttk.Button(status_tab, text="Atualizar o AUM", command=lambda: self._start("aum"))
        self.aum_button.pack(anchor="w", pady=(8, 0))
        footer = ttk.Frame(status_tab)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Label(footer, textvariable=self.schedule_state, style="Muted.TLabel", wraplength=500).pack(side="left")
        ttk.Button(footer, text="Copiar diagnóstico", command=self._copy_diagnostic).pack(side="right")

        def setting(label: str, variable: tk.StringVar, browse: bool = False):
            ttk.Label(config_tab, text=label).pack(anchor="w", pady=(10, 3))
            line = ttk.Frame(config_tab)
            line.pack(fill="x")
            ttk.Entry(line, textvariable=variable).pack(side="left", fill="x", expand=True)
            if browse:
                ttk.Button(line, text="Procurar...", command=lambda: self._browse(variable)).pack(side="left", padx=(7, 0))

        setting("Pasta usada pelo Apollo para procurar as atualizações", self.dest_var, browse=True)
        setting("Arquivo JSON central (HTTPS ou pasta de rede UNC — opcional)", self.remote_var)
        setting("Endereço direto do ZIP para fallback", self.fallback_var)
        setting("Intervalo da verificação automática (minutos)", self.interval_var)
        ttk.Checkbutton(config_tab,
                        text="Confirmo que a pasta de destino é exclusiva para atualizações e pode ser substituída",
                        variable=self.exclusive_var).pack(anchor="w", pady=(14, 4))
        ttk.Label(config_tab, text="A publicação troca a pasta completa. Não ative em pastas que contenham dados particulares.",
                  foreground="#99551a", wraplength=650).pack(anchor="w", pady=(1, 12))
        setting_controls = ttk.Frame(config_tab)
        setting_controls.pack(anchor="w")
        ttk.Button(setting_controls, text="Salvar configurações", command=self._save).pack(side="left", padx=(0, 8))
        ttk.Button(setting_controls, text="Assistente de configuração", command=self._first_run_wizard).pack(side="left")
        ttk.Label(config_tab, text="Se a tarefa Windows já estiver ativa, reative-a na aba Automação após alterar o intervalo.",
                  style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=(12, 0))

        ttk.Label(automation_tab, text="Agendador de Tarefas do Windows", style="Section.TLabel").pack(anchor="w")
        ttk.Label(automation_tab,
                  text="Atualiza sem manter esta janela aberta. No piloto, a tarefa utiliza a sessão do usuário "
                       "que a ativou e só funciona enquanto essa conta estiver conectada.",
                  style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=(5, 14))
        schedule_details = ttk.LabelFrame(automation_tab, text="Execução automática", padding=(12, 10))
        schedule_details.pack(fill="x", pady=(0, 14))
        schedule_details.columnconfigure(1, weight=1)
        for row, (label, var) in enumerate((("Situação", self.schedule_state),
                                             ("Próxima execução", self.schedule_next),
                                             ("Última execução", self.schedule_last),
                                             ("Último resultado", self.schedule_result),
                                             ("Programa utilizado", self.schedule_source))):
            ttk.Label(schedule_details, text=label, style="Muted.TLabel").grid(
                row=row, column=0, sticky="nw", padx=(0, 18), pady=7)
            ttk.Label(schedule_details, textvariable=var, wraplength=490).grid(
                row=row, column=1, sticky="w", pady=7)
        schedule_buttons = ttk.Frame(automation_tab)
        schedule_buttons.pack(anchor="w")
        self.sched_install_button = ttk.Button(schedule_buttons, text="Ativar / Atualizar", command=lambda: self._schedule_command("install"))
        self.sched_install_button.pack(side="left", padx=(0, 7))
        self.sched_run_button = ttk.Button(schedule_buttons, text="Executar agora", command=lambda: self._schedule_command("run"))
        self.sched_run_button.pack(side="left", padx=(0, 7))
        self.sched_remove_button = ttk.Button(schedule_buttons, text="Desativar", command=self._confirm_unschedule)
        self.sched_remove_button.pack(side="left", padx=(0, 7))
        ttk.Button(schedule_buttons, text="Atualizar estado", command=self._refresh_schedule_async).pack(side="left")
        ttk.Label(automation_tab,
                  text="A tarefa pode alterar o diretório de atualização mesmo com a interface fechada. "
                       "Antes de usar em produção, valide que o Apollo não está consumindo arquivos durante a troca.",
                  wraplength=650, foreground="#99551a").pack(anchor="w", pady=(18, 0))

        tray_box = ttk.LabelFrame(automation_tab, text="Ícone na bandeja do Windows", padding=(12, 10))
        tray_box.pack(fill="x", pady=(16, 0))
        ttk.Label(tray_box, textvariable=self.tray_autostart, style="Muted.TLabel", wraplength=630).pack(anchor="w")
        tray_buttons = ttk.Frame(tray_box)
        tray_buttons.pack(anchor="w", pady=(9, 5))
        ttk.Button(tray_buttons, text="Abrir ícone agora", command=lambda: self._tray_command('start')).pack(side="left", padx=(0, 7))
        ttk.Button(tray_buttons, text="Iniciar com Windows", command=lambda: self._tray_command('enable')).pack(side="left", padx=(0, 7))
        ttk.Button(tray_buttons, text="Desativar início", command=lambda: self._tray_command('disable')).pack(side="left", padx=(0, 7))
        ttk.Label(tray_box, text="Fechar ou sair da bandeja NÃO desativa a tarefa agendada. "
                  "O ícone é opcional e só fica visível quando o usuário está conectado.",
                  style="Muted.TLabel", wraplength=630).pack(anchor="w", pady=(5, 0))

        logs_bar = ttk.Frame(logs_tab)
        logs_bar.pack(fill="x", pady=(0, 7))
        ttk.Label(logs_bar, text="Eventos recentes deste computador", style="Section.TLabel").pack(side="left")
        ttk.Button(logs_bar, text="Atualizar histórico", command=self._refresh_logs).pack(side="right")
        self.log_text = tk.Text(logs_tab, wrap="word", height=17, state="disabled",
                                font=("Consolas", 9), borderwidth=1, relief="solid", padx=8, pady=8)
        self.log_text.pack(fill="both", expand=True)
        ttk.Label(logs_tab, text="Os registros locais são rotacionados para limitar o espaço utilizado.",
                  style="Muted.TLabel").pack(anchor="w", pady=(7, 0))

    def _first_run_wizard(self):
        """Assistente local de dois caminhos: nunca ativa a tarefa sem confirmação."""
        dialog = tk.Toplevel(self.root)
        dialog.title('Configuração inicial — Apollo Update Manager')
        dialog.transient(self.root)
        dialog.resizable(False, False)
        shell = ttk.Frame(dialog, padding=18)
        shell.pack(fill='both', expand=True)
        ttk.Label(shell, text='Configurar este computador', style='Section.TLabel').pack(anchor='w', pady=(0, 8))
        ttk.Label(shell, text='Escolha a pasta exclusiva onde o Apollo procura os pacotes e, '
                  'opcionalmente, o endereço do JSON central. Nenhuma atualização será instalada agora.',
                  wraplength=455).pack(anchor='w', pady=(0, 12))
        local = tk.StringVar(value=self.dest_var.get())
        central = tk.StringVar(value=self.remote_var.get())
        exclusive = tk.BooleanVar(value=self.exclusive_var.get())
        ttk.Label(shell, text='Pasta de atualizações do Apollo').pack(anchor='w')
        entry_row = ttk.Frame(shell)
        entry_row.pack(fill='x', pady=(3, 12))
        ttk.Entry(entry_row, textvariable=local, width=53).pack(side='left', fill='x', expand=True)
        ttk.Button(entry_row, text='Procurar', command=lambda: self._browse(local)).pack(side='left', padx=(6, 0))
        ttk.Label(shell, text='JSON central (HTTPS ou UNC; opcional)').pack(anchor='w')
        ttk.Entry(shell, textvariable=central, width=64).pack(fill='x', pady=(3, 12))
        ttk.Checkbutton(shell, variable=exclusive, text='Confirmo que a pasta é exclusiva para atualizações').pack(anchor='w')
        ttk.Label(shell, text='Não marque se houver arquivos particulares na pasta. A tarefa automática '
                  'será ativada separadamente na aba Automação.', wraplength=455,
                  foreground='#99551a').pack(anchor='w', pady=(8, 13))
        actions = ttk.Frame(shell)
        actions.pack(fill='x')
        def save():
            self.dest_var.set(local.get().strip())
            self.remote_var.set(central.get().strip())
            self.exclusive_var.set(exclusive.get())
            settings = Settings.load(self.app.config_path)
            settings.destino = self.dest_var.get()
            settings.url_config_remota = self.remote_var.get()
            settings.destino_exclusivo_confirmado = self.exclusive_var.get()
            try:
                settings.save(self.app.config_path)
                self.app.settings = settings
            except Exception as exc:
                messagebox.showerror('Configuração inicial', str(exc), parent=dialog)
                return
            dialog.destroy()
            self._refresh_state()
            messagebox.showinfo('Configuração salva', 'Configuração concluída. '
                                'Para ativar a verificação automática, acesse a aba Automação.', parent=self.root)
        ttk.Button(actions, text='Salvar e continuar', command=save).pack(side='right')
        ttk.Button(actions, text='Cancelar', command=dialog.destroy).pack(side='right', padx=(0, 8))
        dialog.update_idletasks()
        dialog.geometry(f'+{self.root.winfo_rootx() + 90}+{self.root.winfo_rooty() + 85}')
        dialog.wait_visibility()
        dialog.grab_set()

    def _browse(self, var):
        selected = filedialog.askdirectory(title="Pasta de atualização")
        if selected:
            var.set(selected)

    def _copy_diagnostic(self):
        summary = format_diagnostic(
            version=self.version.get(), destination=self.dest_var.get(),
            config_path=str(self.app.config_path), remote_origin=self.origin.get(),
            checked=self.last_check.get(), installed=self.last_install.get(),
            audit=self.audit_status.get(), schedule=self.schedule_state.get(),
            last_run=self.schedule_result.get(),
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(summary)
        messagebox.showinfo("Diagnóstico copiado", "Resumo copiado para a área de transferência. "
                            "Confira os caminhos locais antes de compartilhar.")

    def _reload_settings(self):
        s = Settings.load(self.app.config_path)
        self.dest_var.set(s.destino)
        self.remote_var.set(s.url_config_remota)
        self.fallback_var.set(s.url_fallback)
        self.interval_var.set(str(s.intervalo_minutos))
        self.exclusive_var.set(s.destino_exclusivo_confirmado)

    def _save(self):
        if self.busy:
            messagebox.showwarning("Em execução", "Não altere configurações enquanto uma atualização estiver em execução.")
            return
        try:
            s = Settings.load(self.app.config_path)
            old_dest = s.destino
            s.destino = self.dest_var.get().strip()
            s.url_config_remota = self.remote_var.get().strip()
            if self.fallback_var.get() != self.app.settings.url_fallback:
                s.url_fallback = self.fallback_var.get().strip()
            s.intervalo_minutos = int(self.interval_var.get())
            s.destino_exclusivo_confirmado = self.exclusive_var.get()
            if old_dest != s.destino and s.destino_exclusivo_confirmado:
                if not messagebox.askyesno("Confirmar nova pasta", f"Você confirma que {s.destino} é exclusiva "
                                          "para atualizações e poderá ser substituída integralmente?"):
                    return
            s.save(self.app.config_path)
            self.app.settings = s
            messagebox.showinfo("Configurações", "Configurações salvas. Se o agendamento estiver ativo, "
                                "vá à aba Automação e clique em Ativar / Atualizar para aplicar o intervalo.")
        except Exception as exc:
            messagebox.showerror("Erro de configuração", str(exc))

    def _refresh_schedule_async(self):
        def worker():
            try:
                self.queue.put(("schedule_status", scheduler.status()))
            except Exception as exc:
                self.queue.put(("schedule_error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def _confirm_unschedule(self):
        if not self.busy and messagebox.askyesno("Desativar automação", "Remover a tarefa automática do Windows? "
                                                "A atualização manual continuará funcionando."):
            self._schedule_command("remove")

    def _schedule_command(self, action: str):
        if self.busy:
            return
        if action == "install":
            if getattr(sys, 'frozen', False):
                try:
                    previous = scheduler.status()
                except Exception as exc:
                    messagebox.showerror('Agendamento', f'Não foi possível consultar a tarefa existente: {exc}')
                    return
                if previous.get('instalado') and not previous.get('aponta_para_esta_instalacao'):
                    origin = previous.get('origem')
                    if origin not in ('python_piloto', 'executavel'):
                        messagebox.showerror('Migração bloqueada',
                            'Existe uma tarefa com este nome apontando para um comando não reconhecido. '
                            'Revise-a manualmente no Agendador antes de continuar.')
                        return
                    if not messagebox.askyesno('Migrar agendamento',
                            'A tarefa atual aponta para outra instalação (' + str(origin) + '). '
                            'Substituí-la pelo executável instalado? A pasta do Apollo não será alterada agora.'):
                        return
            if not messagebox.askyesno("Ativar automação", "O Windows fará verificações periódicas "
                                       "e poderá substituir a pasta de atualizações sem outra confirmação. "
                                       "Confirma que a pasta é exclusiva e já foi validada?"):
                return
        self.busy = True
        self._toggle_buttons("disabled")
        self.schedule_state.set("Aguardando resposta do Windows...")
        def worker():
            try:
                if action == "install":
                    result = scheduler.install(self.app.config_path)
                elif action == "remove":
                    result = scheduler.remove()
                else:
                    result = scheduler.run_now()
                self.queue.put(("schedule_complete", result))
            except Exception as exc:
                self.queue.put(("schedule_action_error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def _toggle_buttons(self, state: str):
        for button in (self.check_button, self.update_button, self.audit_button, self.aum_button,
                       self.rollback_button, self.sched_install_button,
                       self.sched_run_button, self.sched_remove_button):
            button.configure(state=state)

    def _confirm_rollback(self):
        if self.busy:
            return
        if messagebox.askyesno("Confirmar restauração",
                               "A pasta atual será substituída pelo último backup validado.\n\n"
                               "Feche o Apollo Desktop e confirme que nenhuma atualização está em uso.\n\n"
                               "O pacote revertido ficará bloqueado até que uma nova publicação seja detectada.\n\n"
                               "Deseja continuar?"):
            self._start("rollback")

    def _start(self, action: str):
        if self.busy:
            return
        self.busy = True
        self._toggle_buttons("disabled")
        self.progress_bar["value"] = 0
        self.progress_label.set("Operação iniciada...")
        self.status.set({"audit": "Auditando arquivos locais...",
                         "rollback": "Restaurando a versão anterior...",
                         "check": "Verificando servidor...",
                         "update": "Verificando servidor..."}.get(action, "Preparando..."))
        threading.Thread(target=self._work, args=(action,), daemon=True).start()

    def _work(self, action: str):
        updater = None
        try:
            updater = ApolloUpdater(self.app.config_path,
                                    progress=lambda msg, pct: self.queue.put(("progress", (msg, pct))))
            if action == "audit":
                result = updater.audit(deep=True)
            elif action == "rollback":
                result = updater.rollback()
            elif action == "aum":
                from .self_update import launch_self_update
                updater.resolve_source()
                result = ("Atualização do AUM iniciada" if launch_self_update(updater, force=True)
                          else "Nenhuma atualização do AUM iniciada. Confira a versão e o histórico.")
            else:
                result = updater.run(check_only=action == "check")
            self.queue.put(("complete", result))
        except Exception as exc:
            if updater is not None:
                try:
                    updater.log(f"ERRO: {exc}")
                except Exception:
                    pass
            self.queue.put(("error", str(exc)))

    def _refresh_state(self):
        self._sync_fallback_display()
        try:
            current_state = self.app.state()
            previous = current_state.get("ultimo_sucesso", {})
            checked = current_state.get("ultima_verificacao", {})
            remote = previous.get("remoto", {})
            self.version.set(remote.get("versao", "—"))
            self.last_check.set(_local_date(checked.get("em", "")))
            self.last_install.set(_local_date(previous.get("concluido_em", "")))
            self.remote_etag.set(checked.get("etag", "—"))
            self.origin.set(checked.get("origem_config", previous.get("origem_config", "—")))
            backup = current_state.get("backup_info", {})
            self.backup_version.set(backup.get("remoto", {}).get("versao", "—"))
            audited = current_state.get("ultima_auditoria", {})
            self.audit_status.set(_local_date(audited.get("em", "")) if audited else "—")
            from .self_update import cached_metadata, public_key
            meta = cached_metadata(self.app.data_dir / "aum_remoto_cache.json", public_key())
            self.aum_remote.set(meta["versao"] if meta else "—")
        except Exception:
            pass
        try:
            record = read_json(self.app.data_dir / "agendamento_ultimo.json")
            if record:
                self.schedule_result.set(f"{_local_date(record.get('em', ''))} | "
                                         f"{record.get('estado', '—')}: {record.get('resultado', '')[:180]}")
        except (ValueError, OSError):
            pass
        self._refresh_logs()

    def _refresh_logs(self):
        try:
            if self.app.log_path.exists():
                with self.app.log_path.open("rb") as f:
                    f.seek(max(0, f.seek(0, 2) - 150_000))
                    logs = f.read().decode("utf-8", errors="replace")
            else:
                logs = "Nenhuma operação registrada."
        except OSError as exc:
            logs = f"Não foi possível ler o log: {exc}"
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("end", logs)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _poll(self):
        if (self.app.data_dir / "aum_swap.request").exists() and not self.busy:
            s = self.app.settings
            unchanged = (self.dest_var.get() == s.destino and self.remote_var.get() == s.url_config_remota
                         and self.fallback_var.get() == s.url_fallback
                         and self.interval_var.get() == str(s.intervalo_minutos)
                         and self.exclusive_var.get() == s.destino_exclusivo_confirmado)
            if unchanged:
                (self.app.data_dir / "aum_swap.gui").write_text("1", encoding="utf-8")
                self.root.destroy()
                return
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "fallback_sync":
                    self._sync_fallback_display()
                elif kind == "progress":
                    message, pct = payload
                    self.progress_label.set(message)
                    if pct is not None:
                        self.progress_bar["value"] = max(0, min(100, 100 * pct))
                elif kind == "schedule_status":
                    data = payload
                    if not data.get("instalado"):
                        self.schedule_state.set("Agendamento desativado")
                        self.schedule_next.set("—")
                        self.schedule_last.set("—")
                        self.schedule_source.set("Nenhuma tarefa instalada")
                    else:
                        self.schedule_state.set(f"Ativado no Windows ({data.get('situacao', '—')})")
                        self.schedule_next.set(_local_date(data.get("proxima", "")))
                        self.schedule_last.set(_local_date(data.get("ultima", "")))
                        origin = data.get('origem')
                        if data.get('aponta_para_esta_instalacao'):
                            self.schedule_source.set('Executável atual — migração concluída')
                        elif origin == 'python_piloto':
                            self.schedule_source.set('Projeto Python anterior — migração pendente')
                        elif origin == 'executavel':
                            self.schedule_source.set('Outro executável — reativar após confirmar')
                        else:
                            self.schedule_source.set('Tarefa não reconhecida — revisar manualmente')
                    self._refresh_state()
                elif kind == "schedule_error":
                    self.schedule_state.set("Não foi possível consultar o Windows: " + str(payload)[:180])
                    self.schedule_source.set("Não foi possível verificar")
                elif kind in ("schedule_complete", "schedule_action_error"):
                    self.busy = False
                    self._toggle_buttons("normal")
                    if kind == "schedule_action_error":
                        messagebox.showerror("Automação Windows", str(payload))
                    else:
                        self.status.set(str(payload))
                        messagebox.showinfo("Automação Windows", str(payload))
                    self._refresh_state()
                    self._refresh_schedule_async()
                else:
                    self.busy = False
                    self._toggle_buttons("normal")
                    humanized = str(payload).replace("SEM_ALTERACAO", "Nenhuma nova atualização") \
                        .replace("ATUALIZADO", "Atualização preparada") \
                        .replace("ATUALIZACAO_DISPONIVEL", "Nova atualização disponível") \
                        .replace("PACOTE_ANTIGO_BLOQUEADO", "Pacote antigo bloqueado") \
                        .replace("ROLLBACK_BLOQUEADO", "Pacote revertido bloqueado") \
                        .replace("ARQUIVOS_LOCAIS_INVALIDOS", "Arquivos locais inconsistentes") \
                        .replace("INTEGRIDADE_OK", "Integridade confirmada") \
                        .replace("RESTAURADO", "Versão anterior restaurada")
                    self.status.set(humanized)
                    self.progress_label.set("Operação concluída" if kind == "complete" else "Falha na operação")
                    if kind == "error":
                        messagebox.showerror("Apollo Update Manager", str(payload))
                    self._refresh_state()
        except queue.Empty:
            pass
        self.root.after(130, self._poll)

    def run(self):
        self.root.mainloop()


def main(config_path: Path | None = None, initial_tab: str = "status"):
    Window(config_path, initial_tab=initial_tab).run()
