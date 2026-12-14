# PipeRFriM — análise de flexibilidade de tubulação

Programa de análise de tubulação na mesma lógica do CAESAR II: elementos FROM→TO com ΔX/ΔY/ΔZ, curvas, rígidos,
redutores, juntas de expansão, restrições (âncora, guias, batentes, apoios unidirecionais com folga e atrito), suportes
de mola projetados (variável ou carga constante), tês com SIF, forças, deslocamentos impostos, cargas uniformes e casos de
carga SUS/OPE/EXP/OCC/HYD/Alt-SUS. Tensões pela ASME B31.3.

## Projeto novo
Arquivo › Novo projeto (Ctrl+N): a entrada é como o Piping Input do CAESAR — um elemento por vez (DE → PARA, ΔX/ΔY/ΔZ),
seção por NPS e schedule (ASME B36.10M) ou Ø/parede, T1–T9, P1–P9, HP, material, densidades e as caixas auxiliares
(curva, rígido, restrições, SIF/tês, forças, deslocamentos, uniformes, admissíveis, redutor, junta de expansão, molas).
"Continuar" cria o próximo elemento herdando as propriedades. O 3D acompanha a digitação. Casos de carga em F4
(recomendados como o CAESAR). O projeto é salvo em `.pfm`.

Janela no arranjo do CAESAR: vista 3D no centro (fundo escuro, vistas Iso/Frente/Topo/Lateral), formulário do elemento
à esquerda, dados auxiliares em abas à direita, e embaixo Lista de elementos / Casos de carga / Resultados / Mensagens.
Barra de ferramentas e menu Editar: ◀ Anterior, Próximo ▶, Continuar, Dividir (Break: nó novo no meio), Excluir,
Localizar nó (Ctrl+F). Clicar num nó do 3D leva o formulário ao elemento dele. Os painéis podem ser movidos ou soltos.

## Motores de análise
- **Motor de flexibilidade próprio** (sempre instalado) — viga de Timoshenko com curva pelo fator de flexibilidade k da B31.3,
  apoios não lineares (unidirecional, folga, atrito de Coulomb), casos combinados e tensões B31.3.
- **OpenSees** (opcional, instalado pelo instalador) — verificação independente do mesmo modelo (deslocamentos e reações).

## Entradas
- `.pfm` (projeto do PipeRFriM), `.C2` (modelo do CAESAR II), `.CII` (arquivo neutro), `_INPUT.TXT` (relatório de entrada do CAESAR);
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
