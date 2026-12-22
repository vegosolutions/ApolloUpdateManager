"""Entrada independente da pasta atual para agendamento com pythonw.exe no Windows."""
import sys
from apollo_manager.__main__ import main

if __name__ == "__main__":
    sys.argv.insert(1, "--agendado")
    raise SystemExit(main())
