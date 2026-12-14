import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.setdefault("PIPERFRIM_SEM_ATUALIZACAO", "1")      # testes não procuram versão nova no GitHub

# testes que comparam com modelos REAIS do CAESAR (dados de cliente: ficam só na máquina, fora do git)
DADOS = pathlib.Path(__file__).parent / "dados"
collect_ignore = []
if not (DADOS / "caso_a").exists():
    collect_ignore += ["test_contra_caesar.py", "test_leitor_cii.py"]
if not (DADOS / "caso_b").exists():
    collect_ignore += ["test_leitor_c2.py"]
