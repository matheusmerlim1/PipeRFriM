"""Compila dist/PipeRFriM-Instalador.exe (vai como arquivo do release no GitHub) com o csc.exe do .NET Framework que
vem no Windows. uso: python -P ferramentas/gerar_instalador.py
--teste=<url do zip>,<pasta> gera <pasta>/teste.exe, que baixa dessa url e não toca no registro nem nos atalhos de
verdade."""
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = RAIZ / "ferramentas" / "instalador"
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
SAIDA = RAIZ / "dist" / "PipeRFriM-Instalador.exe"
extra = []
for a in sys.argv[1:]:
    if a.startswith("--teste="):
        url, pasta = a[8:].split(",", 1)
        SAIDA = Path(pasta) / "teste.exe"
        cs = Path(pasta) / "Teste.cs"
        cs.write_text(f'static class Teste {{ public const string Url = @"{url}", Pasta = @"{pasta}"; }}', encoding="utf-8")
        extra = ["/define:TESTE", str(cs)]
SAIDA.parent.mkdir(parents=True, exist_ok=True)
cmd = [str(CSC), "/nologo", "/target:winexe", "/optimize+", "/codepage:65001", "/platform:anycpu", f"/out:{SAIDA}",
       f"/win32manifest:{FONTE / 'app.manifest'}", f"/resource:{FONTE / 'licenca_opensees.txt'},licenca.txt",
       "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", "/r:System.Core.dll", "/r:Microsoft.CSharp.dll",
       "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll", str(FONTE / "Instalador.cs"), *extra]
cod = subprocess.call(cmd)
if cod == 0:
    print(f"{SAIDA} ({SAIDA.stat().st_size // 1024} KB)")
sys.exit(cod)
