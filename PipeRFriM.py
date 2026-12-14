"""Inicia o PipeRFriM (interface). Uso: python PipeRFriM.py [modelo.C2|.CII|.pcf|_INPUT.TXT]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from interface.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
