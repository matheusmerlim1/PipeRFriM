"""Inicia o PipeRFriM (interface). Uso: python PipeRFriM.py [modelo.C2|.CII|.pcf|_INPUT.TXT]"""
import os
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):   # 1 thread: ~200× mais rápido (piperan)
    os.environ.setdefault(_v, "1")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from interface.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
