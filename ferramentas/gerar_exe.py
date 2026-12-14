"""Gera dist/PipeRFriM/PipeRFriM.exe (pasta única, com o motor de flexibilidade próprio; o OpenSees.exe NÃO vai junto:
o instalador o baixa do site oficial se o usuário marcar) e o pacote do release, dist/PipeRFriM-windows.zip + .sha256,
que o instalador baixa. uso: python -P ferramentas/gerar_exe.py  (antes: python -P ferramentas/gerar_instalador.py)"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NOME = "PipeRFriM"


def em_uso(exe: Path) -> bool:
    """PipeRFriM.exe aberto fica travado para escrita: o PyInstaller apagaria a pasta pela metade."""
    if not exe.exists():
        return False
    try:
        with open(exe, "ab"):
            return False
    except PermissionError:
        return True


DIST = sys.argv[1] if len(sys.argv) > 1 else str(RAIZ / "dist")
if em_uso(Path(DIST) / NOME / f"{NOME}.exe"):
    sys.exit(f"{NOME}.exe está aberto: feche o programa e rode de novo")
cmd = [sys.executable, "-P", "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", DIST,
       "--workpath", str(RAIZ / "build"), "--specpath", str(RAIZ / "build"), "--windowed", "--onedir", "--name", NOME,
       "--collect-submodules", "vtkmodules", "--collect-data", "pyvista",          # vista 3D
       "--icon", str(RAIZ / "interface" / "recursos" / "piperfrim.ico"),
       "--add-data", f"{RAIZ / 'interface' / 'recursos'}{os.pathsep}interface/recursos",   # logotipo da janela
       "--exclude-module", "tkinter", "--exclude-module", "IPython", "--exclude-module", "jupyter",
       "--exclude-module", "PyQt5", "--exclude-module", "PyQt6", "--exclude-module", "pytest",
       str(RAIZ / "PipeRFriM.py")]
cod = subprocess.call(cmd, cwd=RAIZ)
if cod == 0:                                   # commit de onde o exe saiu → o programa sabe se há versão nova no GitHub
    sys.path.insert(0, str(RAIZ))
    from piperan.atualizacao import gravar_versao
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    data = subprocess.run(["git", "log", "-1", "--format=%cs"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    print("versão:", gravar_versao(Path(DIST) / NOME, sha, data))
    inst = RAIZ / "dist" / f"{NOME}-Instalador.exe"
    if inst.exists():
        shutil.copy2(inst, Path(DIST) / NOME)              # renova o instalador junto com a atualização
    pacote = Path(shutil.make_archive(str(Path(DIST) / f"{NOME}-windows"), "zip", DIST, NOME))
    resumo = hashlib.sha256(pacote.read_bytes()).hexdigest()
    Path(f"{pacote}.sha256").write_text(f"{resumo}  {pacote.name}\n", encoding="ascii", newline="\n")
    print(f"pacote: {pacote} ({pacote.stat().st_size / 1e6:.0f} MB)")
sys.exit(cod)
