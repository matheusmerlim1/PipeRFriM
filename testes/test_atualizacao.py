"""Atualização (piperan/atualizacao.py + interface/atualizacao_ui.py), sem rede: GitHub falso por `abrir`.
Regressões de 15/dez: o diálogo chamava pai._descartar_ok / pai.modificado, que não existem na janela
(_pode_descartar / sujo) — com alterações não salvas ele abria o instalador ou a 2ª cópia ANTES de perguntar, e se o
usuário cancelasse ficavam o instalador esperando ou dois programas abertos; renovar_instalador nunca era chamado."""
import io
import json
import urllib.error

import pytest
from PySide6 import QtWidgets as W

from interface import atualizacao_ui as U
from piperan import atualizacao as A


def _github(respostas):
    """abrir(req, timeout) falso: devolve o JSON da 1ª chave contida na URL"""
    def abrir(req, timeout=None):
        url = req.full_url
        for chave, js in respostas.items():
            if chave in url:
                if isinstance(js, Exception):
                    raise js
                return io.BytesIO(json.dumps(js).encode())
        raise AssertionError(f"URL inesperada: {url}")
    return abrir


def _commit(sha, msg, data="2026-12-15T10:00:00Z"):
    return {"sha": sha, "commit": {"message": msg, "author": {"date": data, "name": "x"}}}


def test_procurar_lista_as_alteracoes_sem_coautor():
    abrir = _github({"/commits/main": {"sha": "bbb"},
                     "/compare/aaa...main": {"status": "ahead", "commits": [
                         _commit("b1", "Primeira\n\ndetalhe\nCo-Authored-By: alguém"), _commit("bbb", "Segunda")]}})
    r = A.procurar(local="aaa", abrir=abrir, release=False)
    assert r.ha_nova and [a.titulo for a in r.alteracoes] == ["Segunda", "Primeira"]
    assert r.alteracoes[1].corpo == "detalhe" and r.alteracoes[1].data == "2026-12-15"


def test_procurar_no_executavel_usa_o_ultimo_release():
    abrir = _github({"/releases/latest": {"tag_name": "v1.2.0"}, "/commits/v1.2.0": {"sha": "aaa"}})
    r = A.procurar(local="aaa", abrir=abrir, release=True)
    assert not r.ha_nova and r.remoto == "aaa"


def test_procurar_commit_local_fora_do_github_e_sem_rede():
    e404 = urllib.error.HTTPError("u", 404, "nf", {}, None)
    abrir = _github({"/commits/main": {"sha": "bbb"}, "/compare/": e404, "/commits?sha=main": [_commit("bbb", "Topo")]})
    r = A.procurar(local="zzz", abrir=abrir, release=False)
    assert r.ha_nova and r.alteracoes[0].titulo == "Topo"
    r = A.procurar(local="aaa", abrir=_github({"/commits/": urllib.error.URLError("sem rede")}), release=False)
    assert r.erro and not r.ha_nova                           # nunca levanta exceção


def test_local_igual_ou_a_frente_nao_avisa():
    abrir = _github({"/commits/main": {"sha": "bbb"}, "/compare/aaa...main": {"status": "behind", "commits": []}})
    assert not A.procurar(local="aaa", abrir=abrir, release=False).ha_nova


def test_gravar_e_ler_versao_do_executavel(tmp_path):
    A.gravar_versao(tmp_path, "abc123", "2026-12-15")
    assert A.versao_local(tmp_path) == "abc123"


def test_renovar_instalador_troca_so_quando_muda(tmp_path, monkeypatch):
    copia = tmp_path / "local" / "PipeRFriM-Instalador.exe"
    prog = tmp_path / "prog"
    copia.parent.mkdir()
    prog.mkdir()
    copia.write_bytes(b"velho")
    (copia.parent / "pasta.txt").write_text(str(prog), encoding="utf-8")
    monkeypatch.setattr(A, "instalador", lambda: copia)
    (prog / "PipeRFriM-Instalador.exe").write_bytes(b"novo")
    assert A.renovar_instalador(prog) and copia.read_bytes() == b"novo"
    assert not A.renovar_instalador(prog)                      # já igual
    assert not A.renovar_instalador(tmp_path)                  # outra pasta (zip extraído à mão): não mexe


class _Janela(W.QWidget):
    """o que o diálogo usa da janela principal"""
    def __init__(self, descartar):
        W.QApplication.instance() or W.QApplication([])        # antes de qualquer QWidget (senão o Qt aborta)
        super().__init__()
        self.sujo, self.descartar, self.perguntas, self.fechou = True, descartar, 0, False

    def _pode_descartar(self):
        self.perguntas += 1
        return self.descartar

    def closeEvent(self, ev):
        if self.sujo and not self._pode_descartar():           # como a janela de verdade
            ev.ignore()
            return
        self.fechou = True
        ev.accept()


def _dialogo(pai, clone):
    res = A.Resultado("aaa", "bbb", [A.Alteracao("bbb", "Nova")])
    return U.DialogoAtualizacao(pai, res, clone=clone)


@pytest.mark.parametrize("descartar", [False, True])
def test_atualizar_pelo_instalador_pergunta_antes(descartar, monkeypatch):
    chamado = []
    monkeypatch.setattr(A, "instalado_pelo_instalador", lambda raiz=None: True)
    monkeypatch.setattr(A, "chamar_instalador", lambda: chamado.append(1) or True)
    pai = _Janela(descartar)
    _dialogo(pai, clone=False).atualizar()
    assert pai.perguntas == 1                                  # uma pergunta só (não de novo ao fechar)
    assert bool(chamado) == descartar and pai.fechou == descartar


@pytest.mark.parametrize("descartar", [False, True])
def test_reiniciar_pergunta_antes_de_abrir_outra_copia(descartar, monkeypatch):
    abertos = []
    monkeypatch.setattr(U.subprocess, "Popen", lambda *a, **k: abertos.append(a))
    pai = _Janela(descartar)
    _dialogo(pai, clone=True).reiniciar()
    assert pai.perguntas == 1
    assert bool(abertos) == descartar and pai.fechou == descartar
