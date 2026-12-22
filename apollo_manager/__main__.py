"""CLI e automação do Apollo Update Manager. Use python -m apollo_manager --help."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import ApolloUpdater, UpdatesPaused, now_iso, write_json_atomic


def _scheduled_run(config_path: Path | None) -> int:
    """Executa sem console ou janelas; registra o resultado mesmo em caso de falha."""
    manager = None
    result = ""
    kind = "ERRO"
    code = 1
    try:
        manager = ApolloUpdater(config_path)
        if getattr(sys, "frozen", False):
            from .self_update import launch_self_update
            try:
                manager.resolve_source()
                if launch_self_update(manager):
                    result, kind, code = "AUM_ATUALIZACAO_INICIADA", "OK", 0
                    return code
            except UpdatesPaused:
                raise
            except Exception as exc:
                manager.log(f"AUM: atualização adiada ({type(exc).__name__}).")
        result = manager.run()
        kind = "OK"
        code = 0
    except UpdatesPaused as exc:
        kind = "PAUSADO"
        result = str(exc)
        code = 0
    except RuntimeError as exc:
        result = str(exc)
        if "Outra execução do Apollo Update Manager" in result:
            kind = "OCUPADO"
            code = 0  # execução paralela ignorada intencionalmente
    except Exception as exc:
        result = f"{type(exc).__name__}: {exc}"
    finally:
        if manager is not None:
            if kind not in ("OK", "OCUPADO"):
                try:
                    manager.log(f"Agendamento {kind}: {result}")
                except OSError:
                    pass
            try:
                write_json_atomic(
                    manager.data_dir / "agendamento_ultimo.json",
                    {"em": now_iso(), "estado": kind, "resultado": result[:2500]},
                )
            except OSError:
                code = 1
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description="Gerenciador de pacotes do Apollo Desktop")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verificar", action="store_true", help="Checa metadados, sem baixar")
    group.add_argument("--atualizar", action="store_true", help="Baixa e publica, se mudou")
    group.add_argument("--forcar", action="store_true", help="Reinstala mesmo sem mudança/versão inferior")
    group.add_argument("--gui", action="store_true", help="Abre a interface compacta")
    group.add_argument("--tray", action="store_true", help="Mantém o ícone na bandeja do Windows")
    group.add_argument("--iniciar-bandeja", action="store_true", help="Inicia a bandeja na sessão atual")
    group.add_argument("--ativar-bandeja", action="store_true", help="Inicia a bandeja junto com o Windows (usuário atual)")
    group.add_argument("--desativar-bandeja", action="store_true", help="Remove a entrada de inicialização da bandeja")
    group.add_argument("--status-bandeja", action="store_true", help="Consulta a inicialização da bandeja")
    group.add_argument("--auditar", action="store_true", help="Confere tamanho e CRC32 dos arquivos locais, sem internet")
    group.add_argument("--restaurar", action="store_true", help="Restaura a versão anterior validada (rollback)")
    group.add_argument("--agendado", action="store_true", help="Execução automática sem interface; registra resultado em JSON")
    group.add_argument("--agendar", action="store_true", help="Cria/atualiza a tarefa automática no Windows")
    group.add_argument("--desagendar", action="store_true", help="Remove a tarefa automática")
    group.add_argument("--status-agendamento", action="store_true", help="Consulta o Agendador do Windows")
    group.add_argument("--executar-tarefa", action="store_true", help="Dispara uma tarefa automática já cadastrada")
    parser.add_argument("--config", type=Path, help="Caminho personalizado do config.json")
    parser.add_argument("--confirmar-atualizacao", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--aba", choices=("status", "configuracoes", "automacao", "historico"),
                        default="status", help="Aba inicial ao abrir --gui")
    args = parser.parse_args()

    if args.confirmar_atualizacao:
        from .self_update import confirm_start
        confirm_start(Path(args.confirmar_atualizacao[0]), args.confirmar_atualizacao[1])
        return 0

    if args.agendado:
        return _scheduled_run(args.config)

    if args.tray:
        from .tray import main as tray_main
        try:
            tray_main(args.config)
            return 0
        except RuntimeError as exc:
            if "Outra execução do Apollo Update Manager" in str(exc):
                return 0  # ícone já iniciado na sessão
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1

    if any((args.iniciar_bandeja, args.ativar_bandeja, args.desativar_bandeja, args.status_bandeja)):
        from . import tray
        import json
        try:
            if args.iniciar_bandeja:
                tray.launch('--tray', args.config)
                result = 'BANDEJA_INICIADA: caso já estivesse aberta, a segunda instância sairá'
            elif args.ativar_bandeja:
                result = tray.enable_startup(args.config)
            elif args.desativar_bandeja:
                result = tray.disable_startup()
            else:
                result = json.dumps(tray.startup_status(args.config), ensure_ascii=False, indent=2)
            print(result)
            return 0
        except Exception as exc:
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1

    if any((args.agendar, args.desagendar, args.status_agendamento, args.executar_tarefa)):
        from . import scheduler
        try:
            if args.agendar:
                result = scheduler.install(args.config)
            elif args.desagendar:
                result = scheduler.remove()
            elif args.executar_tarefa:
                result = scheduler.run_now()
            else:
                import json
                result = json.dumps(scheduler.status(), ensure_ascii=False, indent=2)
            print(result)
            return 0
        except Exception as exc:
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1

    if args.gui or not any((args.verificar, args.atualizar, args.forcar, args.auditar, args.restaurar)):
        from .gui import main as launch_gui
        launch_gui(args.config, initial_tab=args.aba)
        return 0

    manager = None
    try:
        manager = ApolloUpdater(args.config, progress=lambda m, p: print(f"{m} {f'{p * 100:.1f}%' if p is not None else ''}"))
        if args.auditar:
            result = manager.audit(deep=True)
        elif args.restaurar:
            result = manager.rollback()
        else:
            result = manager.run(check_only=args.verificar, force=args.forcar)
        print(result)
        return 1 if result.startswith(("SEM_MANIFESTO", "SEM_INSTALACAO", "INTEGRIDADE_FALHOU")) else 0
    except Exception as exc:
        if manager is not None:
            try:
                manager.log(f"ERRO: {exc}")
            except OSError:
                pass
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
