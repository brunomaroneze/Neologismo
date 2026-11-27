# Extrator de neologismos do Neoscópio: método

Este documento descreve o método do extrator de candidatos a neologismo do
Neoscópio e do classificador que sugere o processo de formação de cada
candidato. O objetivo é permitir que outros pesquisadores avaliem e
reproduzam os resultados. Ele descreve o código da versão em que foi
escrito. Se o código mudar, o documento precisa acompanhar.

Trechos marcados com **[A PREENCHER]** dependem de informações que não
constam no repositório.

Código de referência:

| Parte | Arquivo |
|---|---|
| Filtro (pipeline de detecção) | `backend/detector/analise.py` |
| Classificador | `backend/detector/classificador.py` |
| Listas de palavras e dados de treino | `backend/detector/dados/` |
| Carga das listas no banco | `backend/detector/management/commands/importar_lexico.py` |
| Saída em CSV | `backend/detector/exportacao.py` |
| Testes automatizados | `backend/detector/tests.py` |

## 1. Pressupostos

O extrator segue o critério lexicográfico de neologia. É candidato a
neologismo a palavra que não consta num corpus de exclusão, isto é, num
conjunto de obras de referência que representam o léxico já
dicionarizado. O extrator só aponta **candidatos**. A decisão sobre o
estatuto neológico de cada um cabe ao pesquisador.

O extrator considera apenas unidades lexicais simples ou hifenizadas
(um *token*). Não detecta neologismos sintagmáticos, semânticos nem
neologismos formados por palavras que já existem no corpus de exclusão.

## 2. Recursos

### 2.1. Corpus de exclusão (léxico)

- **Arquivo:** `backend/detector/dados/lexico.txt.gz`. Contém 479.414 formas
  (lemas e formas flexionadas), uma por linha, em minúsculas.
- **Origem:** [A PREENCHER: obras ou listas que compõem o léxico, edição e
  data de cada uma, e como foram consolidadas.] O arquivo veio da versão
  anterior do extrator (`neologism_detector`, 2025).
- **Ortografia:** a lista é anterior ao Acordo Ortográfico de 1990. Contém,
  por exemplo, "idéia", "vôo", "lingüista" e "antiinflamatório". A seção 3.6
  descreve como o filtro trata isso.
- **Tratamento na carga:** cada forma com trema também é registrada sem o
  trema. Formas com mais de 100 caracteres são descartadas.

### 2.2. VOLP (informação, não exclusão)

- **Arquivo:** `backend/detector/dados/volp.txt.gz`. Contém 314.986 palavras:
  314.819 lemas do VOLP mais 4.540 gentílicos tirados das remissões ("cf.")
  da lista de topônimos (algumas palavras aparecem nas duas listas).
- **Origem:** *Vocabulário Ortográfico da Língua Portuguesa*, da Academia
  Brasileira de Letras. Os dados foram coletados pela busca pública do site
  da ABL (script `extratorvolp.py`, no branch `VOLP` do repositório),
  concluída em 1º de novembro de 2026.
- **Limpeza aplicada:**
  1. remoção das anotações entre parênteses, como timbre ("assembleia (é)")
     e pronúncia do x ("(cs)", "(z)");
  2. remoção de pontuação nas pontas;
  3. conversão para minúsculas;
  4. descarte das entradas com espaço (locuções);
  5. descarte das entradas com caracteres fora do alfabeto português e do
     hífen (por exemplo, "d'água" e "ampère").
- **Uso:** o VOLP **não exclui** candidatos. O candidato que consta no VOLP
  continua na lista, com a indicação "consta no VOLP".

  A ABL vem incorporando neologismos recentes ao VOLP. Dos 615 neologismos
  dos dados de treino (seção 4.2), 145 (24%) estão no VOLP, entre eles
  *deepfake*, *criptoativo*, *antivacina* e *autocuidado*. Usar o VOLP como
  exclusão esconderia esses casos.

### 2.3. Listas de "não é neologismo"

Além do léxico, o filtro exclui as palavras que pesquisadores marcaram como
falsos positivos.

- **Lista geral** (tabela `PalavraIgnorada`): vale para todas as análises.
  Só moderadores e administradores do projeto gravam nela. Cada entrada
  registra a palavra, quem a marcou, a data e a origem:
  - "equipe": marcada por um membro da equipe;
  - "sugestão": sugestão dos usuários confirmada pela equipe;
  - "legado": veio da versão anterior.

  A lista começa com as 620 palavras da versão anterior
  (`backend/detector/dados/ignoradas_legado.txt`). Essas 620 juntam dois
  tipos de entrada, que não se pode mais separar:
  - rejeições feitas pela equipe;
  - palavras que a versão anterior encontrou no dicionário on-line
    Dicio.com.br e registrou automaticamente.
- **Lista pessoal** (tabela `PalavraDescartada`): é o que um usuário sem
  papel na equipe descarta, e vale só para as análises dele. Quando 3 ou
  mais usuários descartam a mesma palavra, ela é oferecida à equipe como
  sugestão para a lista geral.

O estado da lista geral muda com o uso. Para reproduzir uma análise, é
preciso o conteúdo da lista na data em que ela foi feita (seção 6).

### 2.4. Modelo de língua

O extrator usa o spaCy 3.8 com o modelo `pt_core_news_sm` 3.8.0. Ele faz a
tokenização, a segmentação em frases, a etiquetagem morfossintática (classes
do Universal Dependencies), a lematização e o reconhecimento de entidades
nomeadas (rótulos PER, LOC, ORG e MISC).

## 3. Filtro: da entrada à lista de candidatos

### 3.1. Entrada e divisão em blocos

- **Texto colado:** até 20.000 caracteres. O que passar disso é ignorado,
  e o usuário recebe um aviso.
- **Arquivo .txt:** até 300.000 caracteres. A codificação é detectada na
  ordem UTF-8, Windows-1252 e Latin-1, e o caractere nulo é removido.

O texto é processado em blocos de até 20.000 caracteres. O corte de cada
bloco é feito, nesta ordem de preferência:
1. na última quebra de linha da segunda metade do bloco;
2. no último fim de frase ("." , "!" ou "?" seguido de espaço);
3. no último espaço;
4. no limite exato, se não houver nenhum dos anteriores.

Os blocos somados reproduzem o texto original exatamente. Cada bloco é
analisado de forma independente pelo spaCy, e os resultados são somados.
Por isso, uma frase cortada entre dois blocos (caso raro, porque o corte
procura quebras de parágrafo) é segmentada como duas.

### 3.2. Palavras coladas

Textos coletados da web costumam perder quebras de parágrafo, o que gera
tokens como "abrilDa" e "calorAngiologista". Antes da análise, o extrator
insere um espaço sempre que três letras minúsculas são seguidas de uma
maiúscula e uma minúscula. A expressão regular é:

`(?<=[a-záàâãéêíóôõúüç]{3})(?=[A-ZÁÀÂÃÉÊÍÓÔÕÚÜÇ][a-záàâãéêíóôõúüç])`

Com menos de três minúsculas à esquerda, a palavra fica intacta. Isso
preserva grafias de marca como "iPhone", "eSports" e "YouTube". O espaço
inserido só existe para a análise: o texto mostrado ao usuário é o
original.

Foi testada e **descartada** uma regra para palavras coladas sem
maiúscula, que separaria uma palavra do léxico de uma palavra gramatical
(como "atual" + "conforme"). Ela excluiria formações legítimas como
*contraofensiva*, *paraquedas*, *segundona*, *veganos* e particípios em
-da/-do. Essas colagens continuam aparecendo como candidatos.

### 3.3. Exclusões por tipo de token

O token é descartado, e não entra na contagem de palavras, quando é:

- espaço, pontuação, número, URL ou endereço de e-mail (segundo o spaCy);
- uma indicação de hora, segundo `^\d{1,2}h(\d{2})?(min)?$` (por exemplo,
  "9h" e "22h30");
- vazio depois da normalização (seção 3.4).

### 3.4. Normalização

A forma do token é convertida para minúsculas. Em seguida, removem-se todos
os caracteres que não sejam letras do português (a–z, á, à, â, ã, é, ê, í,
ó, ô, õ, ú, ü, ç) ou o hífen, e os hífens das pontas. O lema do spaCy passa
pela mesma normalização.

### 3.5. Exclusões morfossintáticas e de nomes próprios

O token é descartado quando:

- tem menos de 3 letras; ou
- sua classe gramatical não é substantivo (NOUN), adjetivo (ADJ) ou verbo
  (VERB). Isso exclui, entre outros, os nomes próprios (PROPN); ou
- o reconhecedor de entidades o marcou como pessoa, lugar, organização ou
  entidade diversa (PER, LOC, ORG, MISC); ou
- começa com maiúscula e não é a primeira palavra da frase. Essa regra pega
  nomes próprios que o modelo não reconheceu.

**Exceção:** derivados de nome próprio são analisados mesmo com maiúscula
ou marcados como entidade, desde que terminem em -ismo(s), -ista(s) ou
-ização/-izações e tenham pelo menos 4 letras antes do sufixo. Exemplos:
"Bolsonarismo" e "lulista". O sufixo -iano ficou de fora porque gera
muitos nomes próprios (Mariana, Adriano).

### 3.6. Consulta ao corpus de exclusão

Para cada token restante, o extrator monta um conjunto de **formas a
conferir**:

1. a forma normalizada;
2. o lema normalizado;
3. a primeira palavra do lema, quando o lema tem espaço;
4. a forma sem pronome enclítico. São removidos os finais -o, -a, -os, -as,
   -lo, -la, -los, -las, -no, -na, -nos, -nas, -se, -lhe, -lhes, -me e -te
   (com hífen). Se a base terminar em -á, -ê, -i ou -ô, também se acrescenta
   o infinitivo correspondente: "fazê-lo" → "fazê", "fazer";
5. a **grafia anterior ao Acordo Ortográfico** de cada forma acima, porque o
   léxico é anterior ao Acordo. As substituições aplicadas são:
   eia→éia, eio→éio, oia→óia, oio→óio, oic→óic, eic→éic, oid→óid, oo→ôo,
   eem→êem e remoção do hífen. Assim, "ideias" é conferida também como
   "idéias", e "anti-inflamatório" como "antiinflamatório";
6. todas as formas sem trema.

O token é **candidato** se nenhuma dessas formas está no léxico, na lista
geral de "não é neologismo" ou na lista pessoal de quem faz a análise.

Sobre o passo 5: dos 615 neologismos dos dados de treino, só *hidro-aviões*
passa a ser excluído (por "hidroaviões", que está no léxico). É uma variante
gráfica, não um neologismo.

### 3.7. Agrupamento e informações adicionais

- Os candidatos são agrupados pela forma normalizada. Para cada um,
  registram-se o número de ocorrências, a classe gramatical da primeira
  ocorrência, o lema e todas as frases distintas em que aparece.
- **Consta no VOLP:** alguma das formas a conferir está no VOLP.
- **Já no Neoscópio:** a forma ou o lema coincide (sem diferença de
  maiúsculas) com o título de um verbete do banco do projeto.
- A lista é ordenada assim: primeiro os candidatos fora do VOLP e do
  Neoscópio, depois os que constam no VOLP e por último os que já estão no
  Neoscópio. Dentro de cada grupo, por número de ocorrências (decrescente)
  e depois em ordem alfabética.

### 3.8. Saída em CSV

O separador é ponto e vírgula e a codificação é UTF-8 com BOM. Há uma linha
por frase distinta de cada candidato, com estas colunas:

- `neologismo`
- `lema`
- `classe_gramatical`
- `processo_sugerido`
- `confianca`
- `ocorrencias`
- `no_neoscopio` (link do verbete)
- `no_volp` (sim/não)
- `sentenca` (a palavra aparece entre `< >`)

Células que começam com =, +, -, @, tabulação ou retorno de carro recebem
um apóstrofo inicial, para não serem lidas como fórmula em planilhas.

### 3.9. Comportamento num corpus real

Para dar uma ideia do comportamento, o extrator foi rodado nos primeiros
300.000 caracteres de um corpus de notícias da revista *Veja* de 2023, usado
só em testes locais e não distribuído. Usou-se o léxico mais as 620 palavras
da lista legada.

- **Volume:** 46.650 palavras resultaram em 127 candidatos, 24 deles com a
  indicação "consta no VOLP".
- **Tempo:** cerca de 12 s num computador pessoal.
- **Erros que persistem:**
  - compostos hifenizados produtivos (*ex-ministro*,
    *secretário-executivo*). Por decisão do projeto, continuam como
    candidatos;
  - palavras estrangeiras (*shared*, *react*);
  - nomes de marcas e perfis em minúsculas (*gshow*);
  - colagens sem maiúscula (*atualconforme*).

## 4. Classificador do processo de formação

### 4.1. Rótulos

O classificador sugere um destes processos:

- composição neoclássica
- derivação prefixal
- derivação sufixal
- empréstimo
- formação com *splinter*
- composição
- sigla
- outros

Os dados de treino originais usam outros nomes, mapeados assim: "composto
neoclássico", "derivado prefixal", "derivado sufixal", "estrangeirismo",
"splinter", "composto", "sigla" e "outros".

### 4.2. Dados de treino

1. **`backend/detector/dados/treino.csv`:** 615 palavras classificadas
   [A PREENCHER: quem classificou, em que período, com que critérios e se
   houve dupla classificação ou concordância entre anotadores]. É derivado
   de um formulário de classificação usado pelo projeto a partir de 2023.
   A distribuição é muito desigual:

   | Processo | Exemplos |
   |---|---:|
   | composição neoclássica | 512 (83,3%) |
   | derivação prefixal | 30 |
   | empréstimo | 24 |
   | derivação sufixal | 23 |
   | outros | 10 |
   | formação com *splinter* | 8 |
   | composição | 5 |
   | sigla | 3 |

2. **Verbetes aprovados no Neoscópio** que têm o processo de formação
   preenchido. Entram título e processo. Só verbetes **aprovados pela
   moderação** entram. Nada do que usuários comuns fazem no extrator
   (descartes ou análises) entra no treino.

Classes com menos de 3 exemplos no total são descartadas.

### 4.3. Representação das palavras

Cada palavra vira um vetor com duas partes.

**Parte 1: 79 características explícitas,** herdadas da versão anterior.
Todas são calculadas sobre a palavra em minúsculas:

- presença de hífen, comprimento e proporção de vogais;
- 14 indicadores de início, um por prefixo: pré, pós, super, mega, macro,
  micro, anti, auto, co, des, in, re, hiper, inter;
- 21 indicadores de final, um por sufixo: -dade(s), -ção, -ções, -agem,
  -agens, -mento(s), -ico(s), -ica(s), -izar, -ismo(s), -eiro, -eira(s),
  -vel, -veis, -ificar;
- 39 indicadores de grafia estrangeira:
  - presença das letras k, w, y;
  - início em st, sp, sl, sm, sf, sc, sk, sh, th, ph, ch;
  - final em q, t, p, j, h, g, f, d, c, v, b, er, or, ar, ing, est;
  - presença de zz, th, ph, mm, gg, tt, sh, zh, ck;
- 2 indicadores de final português: -ão, -ões.

Os indicadores de prefixo testam só o início da palavra. Por isso,
"co", "in", "re" e "des" também disparam em palavras não prefixadas.

**Parte 2: n-gramas de caracteres.** É uma matriz TF-IDF de n-gramas de 1 a
3 caracteres dentro dos limites da palavra (`analyzer='char_wb'`), com até
5.000 n-gramas, ajustada sobre as palavras de treino.

As duas partes são concatenadas.

### 4.4. Modelo

O modelo é uma floresta aleatória (scikit-learn 1.9, `RandomForestClassifier`)
com estes parâmetros:
- 200 árvores;
- `class_weight='balanced'`, que pondera as classes pelo inverso da
  frequência;
- `random_state=42`;
- demais parâmetros no padrão da biblioteca.

A sugestão é a classe de maior probabilidade, e a **confiança** exibida é
essa probabilidade.

Há uma regra fixa que se sobrepõe ao modelo. Palavras sem hífen, com mais de
6 letras e terminadas em -ismo(s), -ista(s) ou -ização/-izações recebem
"derivação sufixal" com confiança fixa de 0,9. A regra foi introduzida
porque o modelo classificava *bolsonarismo* como composição neoclássica.

O modelo é treinado no servidor no primeiro uso e retreinado a cada 6 horas,
para incorporar os verbetes aprovados nesse intervalo.

### 4.5. Avaliação

Validação cruzada estratificada em 5 partes, só com `treino.csv`
(embaralhamento com semente 42). O vetorizador e o modelo foram ajustados
apenas na parte de treino de cada rodada.

| Configuração | Acurácia | F1 macro |
|---|---:|---:|
| Sempre "composição neoclássica" (linha de base) | 0,833 | — |
| Modelo sem a regra dos sufixos | 0,865 | 0,390 |
| Modelo com a regra dos sufixos (como em produção) | 0,842 | 0,386 |

Desempenho por classe, com a regra dos sufixos:

| Processo | Precisão | Cobertura | F1 | Exemplos |
|---|---:|---:|---:|---:|
| composição neoclássica | 0,93 | 0,93 | 0,93 | 512 |
| derivação prefixal | 0,67 | 0,20 | 0,31 | 30 |
| empréstimo | 0,50 | 0,62 | 0,56 | 24 |
| derivação sufixal | 0,34 | 0,74 | 0,47 | 23 |
| outros | 0,00 | 0,00 | 0,00 | 10 |
| formação com *splinter* | 0,50 | 0,25 | 0,33 | 8 |
| composição | 0,00 | 0,00 | 0,00 | 5 |
| sigla | 1,00 | 0,33 | 0,50 | 3 |

**Interpretação.**
- O ganho do modelo sobre a linha de base é pequeno (3 pontos de acurácia).
  Isso reflete o desequilíbrio dos dados: 83% dos exemplos são de uma única
  classe.
- Fora da composição neoclássica, o desempenho é fraco. Composição e
  "outros" nunca são acertados.
- A regra dos sufixos aumenta a cobertura de derivação sufixal (de 0,52 para
  0,74), mas reduz a precisão. Nos dados de treino há palavras com esses
  finais rotuladas com outros processos.
- A sugestão deve ser tratada como **apoio à classificação manual**, não como
  classificação. A interface avisa para conferir com atenção as sugestões
  com menos de 50% de confiança.

A avaliação não inclui os verbetes aprovados do banco, cujo número muda com
o tempo. O script que gera esses números pode ser incluído no repositório
(seção 6).

## 5. Limitações conhecidas

1. **Corpus de exclusão:** sem a documentação das fontes do léxico
   (seção 2.1), não é possível afirmar a que estado do léxico dicionarizado
   ele corresponde.
2. **Dependência do etiquetador:**
   - um erro de classe gramatical do spaCy pode excluir um neologismo
     (por exemplo, etiquetado como advérbio) ou incluir uma forma não
     neológica;
   - o modelo `sm` é o menor da família.
3. **Nomes próprios em início de frase** podem passar pelo filtro se o
   reconhecedor de entidades não os marcar.
4. **Lemas flexionados:** o VOLP tem só lemas. A indicação "consta no VOLP"
   para uma forma flexionada depende de o spaCy acertar o lema.
5. **Mudança ao longo do tempo:** a lista geral de "não é neologismo" e os
   dados de treino do classificador (verbetes aprovados) mudam com o uso. Os
   resultados de uma mesma análise em datas diferentes podem diferir.
6. **Lista legada:** inclui palavras que hoje seriam consideradas
   neologismos (por exemplo, *lulista*, *atacarejo*, *criptoativos*). A
   equipe pode revê-las no painel.

## 6. Como reproduzir

1. Use o mesmo commit do repositório. As versões das bibliotecas estão
   fixadas em `backend/requirements.txt` e `backend/requirements-modelos.txt`.
2. Carregue as listas com `python manage.py importar_lexico`.
3. Para uma análise idêntica a uma feita no site, também são necessários:
   - o conteúdo da tabela `PalavraIgnorada` na data da análise;
   - os verbetes aprovados com processo de formação na mesma data.

   [A PREENCHER: decidir se o projeto publica instantâneos periódicos
   dessas duas tabelas, por exemplo junto de cada publicação que use o
   extrator.]
4. Os testes automatizados em `backend/detector/tests.py` documentam, com
   exemplos, o comportamento esperado de cada regra do filtro.
