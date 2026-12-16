"""O arquivo .C2 do CAESAR II v14 é um PACOTE dos arquivos clássicos do job (._A entrada, ._J casos de carga,
._N/._E/._B/._C/._R verificação de erros, ._1/._2/._L/._M/._P resultados, .c2db ...).

Formato (visto em 26/nov): para cada arquivo, 32 bytes de cabeçalho + um fluxo zlib; o conteúdo descompactado
começa com 264 bytes de cabeçalho interno (UInt32 264, nome "JOB._X" em ASCII, caminho em UTF-16) e depois os
dados do arquivo. O 2º fluxo do pacote é o banco .c2db (sem nome no cabeçalho).

Quem lê os arquivos do pacote é leitor_c2.arquivos.
"""
import re
import zlib
from pathlib import Path

CAB_INTERNO = 264


def fluxos(c2):
    """[(deslocamento, dados descompactados)] de todos os fluxos zlib do pacote"""
    b = Path(c2).read_bytes()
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

