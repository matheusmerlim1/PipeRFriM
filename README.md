# PipeRFriM — análise de flexibilidade de tubulação

Programa de análise de tubulação na mesma lógica do CAESAR II: elementos FROM→TO com ΔX/ΔY/ΔZ, curvas, rígidos,
redutores, juntas de expansão, restrições (âncora, guias, batentes, apoios unidirecionais com folga e atrito), suportes
de mola projetados (variável ou carga constante), tês com SIF, forças, deslocamentos impostos, cargas uniformes e casos de
carga SUS/OPE/EXP/OCC/HYD/Alt-SUS. Tensões pela ASME B31.3 (curvas de parede fina com a correção de pressão da Nota 7 do Apêndice D, como o CAESAR).

## Projeto novo
Arquivo › Novo projeto (Ctrl+N): a entrada é como o Piping Input do CAESAR — um elemento por vez (DE → PARA, ΔX/ΔY/ΔZ),
seção por NPS e schedule (ASME B36.10M) ou Ø/parede, T1–T9, P1–P9, HP, material, densidades e as caixas auxiliares
(curva, rígido, restrições, SIF/tês, forças, deslocamentos, uniformes, admissíveis, redutor, junta de expansão, molas).
"Continuar" cria o próximo elemento herdando as propriedades. O 3D acompanha a digitação. Casos de carga em F4
(recomendados como o CAESAR). O projeto é salvo em `.pfm`.

Janela no arranjo do Classic Piping Input do CAESAR, com os ícones nos mesmos grupos e posições: em cima, 1ª linha
arquivo (novo, abrir, salvar), editar (recortar, copiar, colar elemento), imprimir/exportar o desenho, inserir elemento
antes/depois, salvar e verificar; 2ª linha lista, verificar erros, rodar em lote, casos de carga, rodar, válvula/flange,
parâmetros, zoom, mouse, modo de desenho (sólido, translúcido, aramado, linha de centro), vistas e o que mostrar no 3D.
À esquerda: navegação (primeiro, anterior, próximo, último, localizar nó, continuar, desfazer/refazer), edição (notas,
dividir, duplicar, distância), nós (coordenadas, renumerar, incremento, fechar laço) e atalhos dos componentes. À direita:
operações em bloco (girar, duplicar, excluir, renumerar trecho), temperatura/pressão em vários elementos e atalhos das
cargas. Cada grupo é uma barra que se arrasta; o arranjo fica gravado (Opções › Restaurar arranjo das barras volta ao
padrão). Menus Arquivo, Editar, Modelo, Ambiente, Global, Opções, Exibir, Ferramentas e Ajuda. Formulário em 3 colunas
(dados do elemento | caixas de marcar e material | abas verticais dos auxiliares, todas visíveis em ordem alfabética).
A engrenagem no canto superior direito abre as configurações: cor do programa (branco, cinza ou preto) e cor própria de
cada parte (menus e barras, entrada, auxiliares, lista/resultados, fundo do 3D, barra de estado).

## Motores de análise
- **Motor de flexibilidade próprio** (sempre instalado) — viga de Timoshenko com curva pelo fator de flexibilidade k da B31.3,
  apoios não lineares (unidirecional, folga, atrito de Coulomb), casos combinados e tensões B31.3.
- **OpenSees** (opcional, instalado pelo instalador) — verificação independente do mesmo modelo (deslocamentos e reações).

## Entradas
- `.pfm` (projeto do PipeRFriM), `.C2` (modelo do CAESAR II), `.CII` (arquivo neutro), `_INPUT.TXT` (relatório de entrada do CAESAR);
- `.pcf` (Piping Component File, de isométrico/modelo 3D) — conversão própria nas mesmas regras do PCF Interface.
- `.SLDASM` (linha do SolidPlant no SOLIDWORKS) — lida direto da montagem, sem gerar PCF: abre um SOLIDWORKS próprio e invisível (precisa do SOLIDWORKS instalado; 1–2 min na primeira linha), só leitura. Tubos, curvas, tês, flanges, juntas, válvulas, Ø, parede, material e pesos vêm das peças; T/P das propriedades da linha (PIPELINE_TEMP, TRACING_SPEC, RATING, SYSTEM, SITE_TEST) quando preenchidas. Suportes da pasta Pipe Support (mesmo suprimidos) viram restrições pelo modelo do catálogo: guia → +Y + GUI (tubo vertical: X e Z), sapata/apoio/tirante → +Y, braçadeira/U-bolt → +Y + GUI, mola → mola a projetar — sempre com aviso para conferir.
- **Suportes prontos** (barra Cargas → *Suporte pronto…*): sapata, sapata com guia/batente, ancoragem, braçadeira/U-bolt, tirante, mola e guia de tubo vertical — o programa desenha o suporte no nó e cria as restrições dele (atrito 0,3 nos que deslizam). Suporte importado do SOLIDWORKS vem com o desenho da peça como foi criada. Barra Exibição: *Suportes 3D* (desenho) e *Restrições* (notações) ligam e desligam separados.
- **SPEC da linha** (.SLDASM e .pcf com PIPING-SPEC): se a biblioteca de specs do PipeSpec estiver na máquina (pasta `pipespec-ets` em Área de Trabalho/Documentos, ou `PIPERFRIM_SPECS`), o programa escolhe a ET pelos códigos dos itens, aplica o sobremetal de corrosão, confere a parede e guarda a curva de limite P × T da classe; ao rodar, avisa se P1/P2 passar do limite na T informada. A biblioteca não vem com o programa.

## Saídas
- Arquivo › Salvar como… › "CAESAR II neutro (*.cii)": o modelo vai para o arquivo neutro do CAESAR (abre no CAESAR II).
  O que o neutro não guarda (casos de carga, molas projetadas…) aparece como aviso em Mensagens.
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
