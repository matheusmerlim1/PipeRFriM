"""O arquivo .C2 do CAESAR II v14 é um PACOTE dos arquivos clássicos do job (._A entrada, ._J casos de carga,
._N/._E/._B/._C/._R verificação de erros, ._1/._2/._L/._M/._P resultados, .c2db ...).

Formato (visto em 26/nov): para cada arquivo, 32 bytes de cabeçalho + um fluxo zlib; o conteúdo descompactado
começa com 264 bytes de cabeçalho interno (UInt32 264, nome "JOB._X" em ASCII, caminho em UTF-16) e depois os
dados do arquivo. O 2º fluxo do pacote é o banco .c2db (sem nome no cabeçalho).

desempacotar(c2, pasta, job) -> {extensão: caminho} grava cada arquivo como <job>.<ext> na pasta.
"""
import os
import re
import zlib

CAB_INTERNO = 264


def fluxos(c2):
    """[(deslocamento, dados descompactados)] de todos os fluxos zlib do pacote"""
    b = open(c2, "rb").read()
    out, i = [], 0
    while True:
        j = b.find(b"x\x9c", i)
        if j < 0: break
        try:
            d = zlib.decompressobj()
            dados = d.decompress(b[j:])
            usado = len(b) - j - len(d.unused_data)
            out.append((j, dados))
            i = j + usado
        except zlib.error:
            i = j + 2
    return out


def nome_interno(dados):
    m = re.search(rb"[\w .-]+\.(_[A-Z0-9]{1,2}|c2db)\b", dados[4:80], re.I)
    return m.group(0).decode("latin1") if m else None


def desempacotar(c2, pasta, job):
    os.makedirs(pasta, exist_ok=True)
    out = {}
    for k, (_, dados) in enumerate(fluxos(c2)):
        if len(dados) < CAB_INTERNO or dados[:4] != b"\x08\x01\x00\x00": continue
        nome = nome_interno(dados)
        if nome:
            ext = os.path.splitext(nome)[1]
        elif k == 1:
            ext = ".c2db"
        else:
            continue
        caminho = os.path.join(pasta, job + ext)
        open(caminho, "wb").write(dados[CAB_INTERNO:])
        out[ext] = caminho
    return out


def conteudo(c2):
    """extensões dos arquivos dentro do pacote (ex. {'._A', '._J', '._P', ...}) — '._P'/'._L' = já analisado"""
    out = set()
    for _, dados in fluxos(c2):
        if len(dados) >= CAB_INTERNO and dados[:4] == b"\x08\x01\x00\x00":
            n = nome_interno(dados)
            if n: out.add(os.path.splitext(n)[1].upper())
    return out
