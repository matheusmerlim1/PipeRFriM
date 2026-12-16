import os

# 15/dez: o OpenBLAS multithread travava np.linalg.solve dentro do pytest (caso B: >20 min; com 1 thread, 13 s)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import pathlib
import tempfile
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.setdefault("PIPERFRIM_SEM_ATUALIZACAO", "1")      # testes não procuram versão nova no GitHub
os.environ["PIPERFRIM_CONFIG"] = os.path.join(tempfile.mkdtemp(prefix="piperfrim_cfg_"), "cfg.ini")  # nada no registro
os.environ["PIPERFRIM_SPECS"] = tempfile.mkdtemp(prefix="piperfrim_specs_")   # sem biblioteca de specs da máquina

# testes que comparam com modelos REAIS do CAESAR (dados de cliente: ficam só na máquina, fora do git)
DADOS = pathlib.Path(__file__).parent / "dados"
collect_ignore = []
if not (DADOS / "caso_a").exists():
    collect_ignore += ["test_contra_caesar.py", "test_leitor_cii.py"]
if not (DADOS / "caso_b").exists():
    collect_ignore += ["test_leitor_c2.py"]
