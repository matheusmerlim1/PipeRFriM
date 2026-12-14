"""Atualização pelo GitHub (repositório público matheusmerlim1/PipeRFriM).

Versão instalada = commit de onde o programa saiu:
  - rodando de um clone do git: `git rev-parse HEAD`;
  - executável (PyInstaller): `versao.json` gravado por ferramentas/gerar_exe.py ao lado do programa.
Nova versão = commits depois desse (API pública do GitHub, sem login) até o topo do main, no clone, ou até o último
release, no executável (commit sem release ainda não tem .exe para baixar). A lista de alterações é o log desses
commits (mensagem, data, autor).
Atualizar: no clone, `git pull --ff-only`; no executável, chama o instalador (ferramentas/instalador), que espera o
programa fechar, troca os arquivos e abre de novo. Sem o instalador (zip extraído à mão), abre a página de download."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPO = "matheusmerlim1/PipeRFriM"
RAMO = "main"
API = f"https://api.github.com/repos/{REPO}"
PAGINA = "https://matheusmerlim1.github.io/PipeRFriM/"
DOWNLOAD = f"https://github.com/{REPO}/releases/latest"
TIMEOUT = 6.0
DESLIGAR = "PIPERFRIM_SEM_ATUALIZACAO"           # variável de ambiente: não procura (testes, máquinas sem rede)


@dataclass
class Alteracao:
    sha: str
    titulo: str
    corpo: str = ""
    data: str = ""
    autor: str = ""


@dataclass
class Resultado:
    local: str | None                    # commit instalado (None = desconhecido)
    remoto: str | None                   # último commit do main
    alteracoes: list[Alteracao] = field(default_factory=list)
    erro: str | None = None

    @property
    def ha_nova(self) -> bool:
        return self.erro is None and bool(self.remoto) and self.remoto != self.local and bool(self.alteracoes)


def raiz_programa() -> Path:
    if getattr(sys, "frozen", False):                        # executável do PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def instalador() -> Path:
    """Cópia que o instalador deixa fora da pasta do programa (Instalador.cs, Cfg.Copia)."""
    return Path(os.environ.get("LOCALAPPDATA", "")) / "PipeRFriM" / "PipeRFriM-Instalador.exe"


def pasta_instalada() -> Path:
    """Pasta escolhida na instalação (pasta.txt, gravado pelo instalador); sem a anotação, a padrão (versão 0.4.0)."""
    try:
        p = (instalador().parent / "pasta.txt").read_text(encoding="utf-8-sig").strip()
        if p:
            return Path(p)
    except (OSError, ValueError):
        pass
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "PipeRFriM"


def instalado_pelo_instalador(raiz: Path | None = None) -> bool:
    return instalador().exists() and (raiz or raiz_programa()).resolve() == pasta_instalada().resolve()


def renovar_instalador(raiz: Path | None = None) -> bool:
    """Depois de uma atualização, troca a cópia do instalador pela que veio no pacote (o instalador antigo só copia a
    si mesmo). True = trocou."""
    raiz = raiz or raiz_programa()
    novo = raiz / "PipeRFriM-Instalador.exe"
    try:
        if not instalado_pelo_instalador(raiz) or novo.read_bytes() == instalador().read_bytes():
            return False
        shutil.copy2(novo, instalador())
        return True
    except OSError:                                          # instalador aberto ou pacote sem ele: fica para a próxima
        return False


def eh_clone(raiz: Path | None = None) -> bool:
    return ((raiz or raiz_programa()) / ".git").exists()


def _git(raiz: Path, *args, timeout=60) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=flags)


def versao_local(raiz: Path | None = None) -> str | None:
    raiz = raiz or raiz_programa()
    if eh_clone(raiz):
        try:
            r = _git(raiz, "rev-parse", "HEAD", timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    for base in (raiz, Path(getattr(sys, "_MEIPASS", raiz))):
        arq = base / "versao.json"
        if arq.exists():
            try:
                return json.loads(arq.read_text(encoding="utf-8")).get("commit") or None
            except (OSError, ValueError):
                return None
    return None


def gravar_versao(destino: Path, commit: str, data: str = "") -> Path:
    """Usado por gerar_exe.py: grava o commit de onde o executável saiu."""
    arq = Path(destino) / "versao.json"
    arq.write_text(json.dumps({"commit": commit, "data": data, "repo": REPO}, ensure_ascii=False), encoding="utf-8")
    return arq


def _baixar_json(url: str, abrir=None):
    abrir = abrir or urllib.request.urlopen
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "PipeRFriM"})
    with abrir(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _alteracao(c: dict) -> Alteracao:
    msg = (c.get("commit") or {}).get("message", "") or ""
    titulo, _, corpo = msg.partition("\n")
    linhas = [l for l in corpo.strip().splitlines() if not l.lower().startswith("co-authored-by:")]
    autor = (c.get("commit") or {}).get("author") or {}
    return Alteracao(sha=c.get("sha", ""), titulo=titulo.strip(), corpo="\n".join(linhas).strip(),
                     data=(autor.get("date") or "")[:10], autor=autor.get("name", ""))


def alteracoes_do_compare(js: dict) -> list[Alteracao]:
    """Resposta de /compare/{local}...main → alterações, a mais nova primeiro."""
    return [_alteracao(c) for c in reversed(js.get("commits") or [])]


def procurar(local: str | None = None, abrir=None, raiz: Path | None = None, release: bool | None = None) -> Resultado:
    """Pergunta ao GitHub se há versão nova: commits no main depois do instalado ou, no executável (release=True),
    até o último release. Nunca levanta exceção: erro vai em .erro."""
    if local is None:
        local = versao_local(raiz)
    if release is None:
        release = bool(getattr(sys, "frozen", False))
    ref = RAMO
    try:
        if release:
            ref = _baixar_json(f"{API}/releases/latest", abrir)["tag_name"]
        topo = _baixar_json(f"{API}/commits/{ref}", abrir)
        remoto = topo.get("sha")
        if not remoto or remoto == local:
            return Resultado(local, remoto)
        if local:
            try:
                cmp = _baixar_json(f"{API}/compare/{local}...{ref}", abrir)
            except urllib.error.HTTPError as e:              # commit local não existe no GitHub (cópia de trabalho)
                if e.code != 404:
                    raise
                cmp = None
            if cmp is not None:
                if cmp.get("status") in ("identical", "behind"):    # local igual ou à frente do GitHub
                    return Resultado(local, remoto)
                return Resultado(local, remoto, alteracoes_do_compare(cmp))
        lista = _baixar_json(f"{API}/commits?sha={ref}&per_page=30", abrir)
        return Resultado(local, remoto, [_alteracao(c) for c in lista])
    except (urllib.error.URLError, OSError, ValueError, KeyError, TimeoutError) as e:
        return Resultado(local, None, erro=f"sem acesso ao GitHub: {e}")


def chamar_instalador() -> bool:
    """Abre o instalador em modo de atualização (ele espera este programa fechar). False = não foi possível."""
    try:
        subprocess.Popen([str(instalador()), "/atualizar"], cwd=str(instalador().parent))
        return True
    except OSError:
        return False


def texto_log(alts: list[Alteracao]) -> str:
    """Caixa de log: uma alteração por bloco (data, commit curto, título e detalhes)."""
    blocos = []
    for a in alts:
        cab = f"{a.data}  {a.sha[:7]}  {a.titulo}".strip()
        blocos.append(cab + (("\n" + "\n".join("    " + l for l in a.corpo.splitlines())) if a.corpo else ""))
    return "\n\n".join(blocos)


def aplicar(raiz: Path | None = None) -> tuple[bool, str]:
    """Atualiza o clone (git pull --ff-only). Devolve (ok, saída). No executável não faz nada (ok=False)."""
    raiz = raiz or raiz_programa()
    if not eh_clone(raiz):
        return False, f"Executável: baixe a versão nova em {DOWNLOAD}"
    try:
        r = _git(raiz, "pull", "--ff-only", "origin", RAMO, timeout=180)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"git não rodou: {e}"
    saida = (r.stdout + r.stderr).strip()
    if r.returncode != 0:
        return False, saida or f"git pull terminou com código {r.returncode}"
    return True, saida


def desligada() -> bool:
    return os.environ.get(DESLIGAR) == "1"
