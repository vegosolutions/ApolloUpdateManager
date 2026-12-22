"""Entrada estável para PyInstaller (não empacotar __main__.py diretamente)."""
from __future__ import annotations

import multiprocessing

from apollo_manager.__main__ import main


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
