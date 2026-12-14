# PipeRFriM — análise de flexibilidade de tubulação

Programa de análise de tubulação na mesma lógica do CAESAR II: elementos FROM→TO com ΔX/ΔY/ΔZ, curvas, rígidos,
restrições (âncora, guias, apoios unidirecionais com folga e atrito), tês com SIF e casos de carga SUS/OPE/EXP/HYD/Alt-SUS.
Tensões pela ASME B31.3.

## Motores de análise
- **Motor de flexibilidade próprio** (sempre instalado) — viga de Timoshenko com curva pelo fator de flexibilidade k da B31.3,
  apoios não lineares (unidirecional, folga, atrito de Coulomb), casos combinados e tensões B31.3.
- **OpenSees** (opcional, instalado pelo instalador) — verificação independente do mesmo modelo (deslocamentos e reações).

## Entradas
- `.C2` (modelo do CAESAR II), `.CII` (arquivo neutro), `_INPUT.TXT` (relatório de entrada do CAESAR);
- `.pcf` (Piping Component File, de isométrico/modelo 3D) — conversão própria nas mesmas regras do PCF Interface.
Material: banco do CAESAR instalado (se houver) ou tabela própria.

## Instalação
Baixe `PipeRFriM-Instalador.exe` da página de releases. Ao abrir, o programa procura versão nova no GitHub, mostra o que
mudou e atualiza sozinho.

## Desenvolvimento
```
pip install -r requirements.txt
python -m pytest -q testes                       # testes sintéticos rodam em qualquer máquina
python PipeRFriM.py                              # interface
python -m piperan.comparar_modelos A.pcf B.C2    # compara dois modelos (geometria física)
```
Testes contra resultados reais do CAESAR usam modelos de projeto que ficam só na máquina (`testes/dados/`, fora do git)
e são pulados quando não existem.
