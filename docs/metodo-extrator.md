# Extrator de neologismos do Neoscópio: método

Este documento descreve o método do extrator de candidatos a neologismo do
Neoscópio. O objetivo é permitir que outros pesquisadores avaliem e
reproduzam os resultados. Ele descreve o código da versão em que foi
escrito. Se o código mudar, o documento precisa acompanhar.

O método segue o de Jesus (2026), em desenvolvimento conjunto com a autora:

> JESUS, Ana Maria Ribeiro de. Neologismos formados por composição
> neoclássica: padrões, morfologia e crítica cultural. *Domínios de
> Lingu@gem*, v. 19, e019050, 2026. DOI: 10.14393/DLv19a2025-50.

Código de referência:

| Parte | Arquivo |
|---|---|
| Filtro (pipeline de detecção) | `backend/detector/analise.py` |
| Listas de palavras | `backend/detector/dados/` |
| Geração da lista do corpus de exclusão | `backend/detector/management/commands/gerar_lista_corpus.py` |
| Carga das listas no banco | `backend/detector/management/commands/importar_lexico.py` |
| Saída em CSV | `backend/detector/exportacao.py` |
| Testes automatizados | `backend/detector/tests.py` |

## 1. Pressupostos

O extrator segue o critério lexicográfico de neologia. É candidata a
neologismo a palavra que não consta no corpus de exclusão, isto é, num
conjunto de textos e listas que representam o léxico já em uso antes do
período estudado. O extrator só aponta **candidatos**. A decisão sobre o
estatuto neológico de cada um cabe ao pesquisador, segundo os critérios de
Jesus (2026): surgimento recente, ausência do corpus de exclusão, intuição
neológica e instabilidade sistemática.

O extrator considera apenas unidades lexicais simples ou hifenizadas
(um *token*). Não detecta neologismos sintagmáticos, semânticos nem
neologismos formados por palavras que já existem no corpus de exclusão.

## 2. Recursos

Todas as listas estão em `backend/detector/dados/`. Cada uma fica num
arquivo separado, para que a origem de cada palavra seja rastreável.

### 2.1. Lista do IME-USP (filtra)

- **Arquivo:** `ime-usp.txt.gz`, com 261.478 formas (lemas e formas
  flexionadas), uma por linha, em minúsculas.
- **Origem:** "Lista de todas as palavras do português brasileiro", de Paulo
  Feofiloff (IME-USP), preparada a partir do dicionário br.ispell de Ricardo
  Ueda Karpischek (projeto descontinuado em 2003). Foi usada a variante
  `br-utf8.txt`, baixada de <https://users.ime.usp.br/~pf/dicios/> em 27 de
  novembro de 2026 (página atualizada em 17 de maio de 2025).
- **Licença:** CC BY 4.0.
- **Ortografia:** a lista é anterior ao Acordo Ortográfico de 1990 ("idéia",
  "vôo"), com o trema já removido pelo autor. A seção 3.6 descreve como o
  filtro trata isso.

### 2.2. Corpus de exclusão (filtra ou informa)

- **Textos:** textos jornalísticos de 2007 a 2019 coletados por raspagem nos
  portais Veja, IstoÉ, Terra, Olhar Digital, G1, R7 e UOL. São 640 arquivos
  .txt e 168.485.934 palavras. É o corpus de exclusão de Jesus (2026). Os
  textos não ficam no repositório; só a lista de palavras gerada a partir
  deles.
- **Arquivo:** `corpus-exclusao.tsv.gz`, com 704.962 formas distintas. Para
  cada uma, registra o número de ocorrências e o primeiro ano em que aparece.
- **Geração:** em duas etapas, com os textos no computador da equipe:
  1. `python manage.py limpar_corpus` junta os textos num arquivo por site e
     ano (`corpus/limpo/<SITE>/<ano>.txt`) e remove as frases repetidas
     dentro de cada site, mantendo a ocorrência mais antiga;
  2. `python manage.py gerar_lista_corpus --ate 2019` gera a lista com os
     anos até o corte.
  - A tokenização pega sequências de letras do português, com hífen interno
    ("ex-ministro"), e converte para minúsculas.
  - A lista atual (704.962 formas) foi gerada antes dessa limpeza, direto dos
    arquivos .zip do corpus.
- **Uso:**
  - formas com **3 ou mais** ocorrências entram no filtro;
  - formas com **1 ou 2** ocorrências não filtram. O candidato aparece com a
    indicação "atestada N vezes no corpus de exclusão, desde ANO".
- **Justificativa do limite:** com o critério estrito (uma ocorrência basta
  para excluir), 223 dos 609 neologismos validados nos dados do projeto
  seriam excluídos. Exemplos: *agroboy* (1 ocorrência, Veja 2016) e
  *bio-internet* (1, Olhar Digital 2019), que Jesus (2026) cita como
  neologismos. Uma ou duas ocorrências podem ser atestações isoladas de uma
  palavra que só se difundiu depois.

  O limite de 3 é um parâmetro (`MIN_OCORRENCIAS_CORPUS`, em
  `backend/detector/models.py`). Efeito de cada valor nos 609 neologismos:

  | Limite | Neologismos excluídos |
  |---:|---:|
  | 1 | 223 |
  | 2 | 126 |
  | 3 | 85 |
  | 5 | 62 |
  | 10 | 36 |

- **Problema conhecido:** parte das páginas antigas foi coletada nos anos
  2020 junto com as barras laterais ("Mais lidas", notícias relacionadas).
  Assim, manchetes recentes entraram em arquivos rotulados de 2007 a 2019.
  Exemplos: menções à covid-19 em 22 arquivos; "adultização" (caso Felca,
  2025) no arquivo G1 de 2019. O volume é pequeno (56 ocorrências de termos
  inequivocamente recentes em 168 milhões de palavras), e o limite de 3
  ocorrências atenua o efeito.

### 2.3. VOLP (informa, não filtra)

- **Arquivo:** `volp.txt.gz`, com 314.986 palavras: os lemas do VOLP mais
  4.540 gentílicos tirados das remissões ("cf.") da lista de topônimos
  (algumas palavras aparecem nas duas listas).
- **Origem:** *Vocabulário Ortográfico da Língua Portuguesa*, da Academia
  Brasileira de Letras. Os dados foram coletados pela busca pública do site
  da ABL (script `extratorvolp.py`, branch `VOLP` do repositório), em 1º de
  novembro de 2026.
- **Disponibilidade:** o arquivo não fica no repositório, por serem dados
  da ABL. Quem instala o Neoscópio precisa gerá-lo com o script acima e
  colocá-lo em `backend/detector/dados/` antes de rodar `importar_lexico`.
  Sem ele, o extrator funciona, só que sem a indicação "consta no VOLP".
- **Limpeza aplicada:**
  1. remoção das anotações entre parênteses (timbre, como "(é)"; pronúncia
     do x, como "(cs)");
  2. remoção de pontuação nas pontas;
  3. conversão para minúsculas;
  4. descarte de locuções (entradas com espaço);
  5. descarte de entradas com caracteres fora do alfabeto português e do
     hífen.
- **Uso:** o candidato que consta no VOLP aparece com a indicação "consta no
  VOLP". A ABL vem incorporando neologismos recentes: 145 dos 615
  neologismos dos dados do projeto estão no VOLP (*deepfake*, *criptoativo*,
  *antivacina*, *autocuidado*...).

### 2.4. Lista de "não é neologismo" da equipe (filtra)

A tabela `PalavraIgnorada` guarda as palavras que moderadores e
administradores marcam como falsos positivos ao validar resultados. Ela vale
para todas as análises e começa vazia. Cada entrada registra a palavra, quem
a marcou, quando, e a origem (marcada pela equipe ou sugestão dos usuários
confirmada pela equipe).

Usuários sem papel na equipe têm uma lista pessoal (`PalavraDescartada`),
que vale só para as análises deles. Quando 3 ou mais usuários descartam a
mesma palavra, ela é oferecida à equipe como sugestão para a lista geral.

A lista da equipe muda com o uso. Para reproduzir uma análise, é preciso o
conteúdo da lista na data em que ela foi feita (seção 5).

### 2.5. Modelo de língua

O extrator usa o spaCy 3.8 com o modelo `pt_core_news_sm` 3.8.0. Ele faz a
tokenização, a segmentação em frases, a etiquetagem morfossintática (classes
do Universal Dependencies), a lematização e o reconhecimento de entidades
nomeadas (rótulos PER, LOC, ORG e MISC).

## 3. Filtro: da entrada à lista de candidatos

### 3.1. Entrada e divisão em blocos

- **Texto colado:** até 20.000 caracteres. O que passar disso é ignorado,
  com aviso ao usuário.
- **Arquivo .txt:** até 300.000 caracteres. A codificação é detectada na
  ordem UTF-8, Windows-1252 e Latin-1, e o caractere nulo é removido.

O texto é processado em blocos de até 20.000 caracteres. O corte de cada
bloco é feito, nesta ordem de preferência:
1. na última quebra de linha da segunda metade do bloco;
2. no último fim de frase ("." , "!" ou "?" seguido de espaço);
3. no último espaço;
4. no limite exato, se não houver nenhum dos anteriores.

Os blocos somados reproduzem o texto original exatamente.

### 3.2. Palavras coladas

Textos coletados da web costumam perder quebras de parágrafo, o que gera
tokens como "abrilDa" e "calorAngiologista". Antes da análise, o extrator
insere um espaço sempre que três letras minúsculas são seguidas de uma
maiúscula e uma minúscula. A expressão regular é:

`(?<=[a-záàâãéêíóôõúüç]{3})(?=[A-ZÁÀÂÃÉÊÍÓÔÕÚÜÇ][a-záàâãéêíóôõúüç])`

Com menos de três minúsculas à esquerda, a palavra fica intacta ("iPhone",
"eSports", "YouTube"). O espaço inserido só existe para a análise: o texto
mostrado ao usuário é o original.

As colagens sem maiúscula ("melhorainda") continuam aparecendo. Uma regra
testada para elas (uma palavra do léxico + uma palavra gramatical) foi
descartada, porque excluiria formações legítimas como *contraofensiva*,
*paraquedas* e *segundona*.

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
- o reconhecedor de entidades do spaCy o marcou como pessoa, lugar,
  organização ou entidade diversa (PER, LOC, ORG, MISC); ou
- começa com maiúscula e não é a primeira palavra da frase. Essa regra pega
  nomes próprios que o modelo não reconheceu.

**Exceção:** derivados de nome próprio são analisados mesmo com maiúscula
ou marcados como entidade, desde que terminem em -ismo(s), -ista(s) ou
-ização/-izações e tenham pelo menos 4 letras antes do sufixo. Exemplos:
"Bolsonarismo" e "lulista".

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
5. a **grafia anterior ao Acordo Ortográfico** de cada forma acima, porque a
   lista do IME é anterior ao Acordo. As substituições aplicadas são
   eia→éia, eio→éio, oia→óia, oio→óio, oic→óic, eic→éic, oid→óid, oo→ôo,
   eem→êem e remoção do hífen. Assim, "ideias" é conferida também como
   "idéias";
6. todas as formas sem trema.

O token é **candidato** se nenhuma dessas formas está no filtro (lista do
IME, palavras com 3 ou mais ocorrências no corpus de exclusão, lista da
equipe) nem na lista pessoal de quem faz a análise.

### 3.7. Agrupamento e informações adicionais

- Os candidatos são agrupados pela forma normalizada. Para cada um,
  registram-se o número de ocorrências no texto, a classe gramatical da
  primeira ocorrência, o lema e todas as frases distintas em que aparece.
- Três informações acompanham o candidato, sem excluí-lo. Cada uma é
  conferida com as formas da seção 3.6:
  - **atestada no corpus de exclusão:** número de ocorrências (1 ou 2) e
    primeiro ano;
  - **consta no VOLP;**
  - **já no Neoscópio:** a forma ou o lema coincide (sem diferença de
    maiúsculas) com o título de um verbete do banco do projeto.
- A lista é ordenada assim:
  1. candidatos sem nenhuma das três indicações;
  2. os atestados no corpus de exclusão;
  3. os que constam no VOLP;
  4. os que já estão no Neoscópio.

  Dentro de cada grupo, por ocorrências no texto (decrescente) e depois em
  ordem alfabética.

### 3.8. Saída em CSV

O separador é ponto e vírgula e a codificação é UTF-8 com BOM. Há uma linha
por frase distinta de cada candidato, com estas colunas:

- `neologismo`
- `lema`
- `classe_gramatical`
- `ocorrencias` (no texto analisado)
- `no_neoscopio` (link do verbete)
- `no_volp` (sim/não)
- `corpus_exclusao_ocorrencias` (0, 1 ou 2)
- `corpus_exclusao_desde` (primeiro ano)
- `sentenca` (a palavra aparece entre `< >`)

Células que começam com =, +, -, @, tabulação ou retorno de carro recebem
um apóstrofo inicial, para não serem lidas como fórmula em planilhas.

### 3.9. Comportamento num texto real

O extrator foi rodado, com as listas reais carregadas no banco, nos
primeiros 300.000 caracteres de notícias da revista *Veja* de 2023 (período
de estudo). O texto foi usado só em teste local e não é distribuído.

- **Volume:** 46.650 palavras resultaram em 52 candidatos: 27 sem
  indicações, 10 só atestados no corpus de exclusão, 7 só no VOLP e 8 com as
  duas indicações.
- **Tempo:** cerca de 10 s num computador pessoal. Um texto colado de 20 mil
  caracteres leva menos de 1 s.
- **Ruído que persiste:**
  - colagens sem maiúscula vindas da coleta ("israelensesjornalistas",
    "melhorainda");
  - termos técnicos (*metilcloroisotiazolinona*, *teriparatida*);
  - grafias erradas ("majoritaria").

  Esses casos ficam para a lista de descartes da equipe.

## 4. Classificador do processo de formação (fora de uso)

O código (`backend/detector/classificador.py`) e os dados de treino
(`backend/detector/dados/treino.csv`) continuam no repositório, mas o
extrator não sugere mais o processo de formação. O classificador foi
retirado depois desta avaliação e volta só depois de revisto.

- **Modelo:**
  - floresta aleatória (scikit-learn 1.9; 200 árvores;
    `class_weight='balanced'`; `random_state=42`);
  - entrada: 79 características explícitas (prefixos, sufixos, padrões de
    grafia estrangeira) mais n-gramas de 1 a 3 caracteres (TF-IDF, até 5.000);
  - uma regra fixa atribui "derivação sufixal" a palavras em -ismo, -ista e
    -ização.
- **Dados de treino:**
  - 615 palavras classificadas no projeto de Jesus (2026) por ela e pelos
    demais pesquisadores;
  - 512 delas (83,3%) são de composição neoclássica, o tema daquele estudo.
- **Avaliação:** validação cruzada estratificada em 5 partes.

  | Configuração | Acurácia | F1 macro |
  |---|---:|---:|
  | Sempre "composição neoclássica" (linha de base) | 0,833 | — |
  | Modelo sem a regra dos sufixos | 0,865 | 0,390 |
  | Modelo com a regra dos sufixos | 0,842 | 0,386 |

  Fora da composição neoclássica, o desempenho é fraco. Composição e
  "outros" nunca são acertados.

## 5. Como reproduzir

1. Use o mesmo commit do repositório. As versões das bibliotecas estão
   fixadas em `backend/requirements.txt` e `backend/requirements-modelos.txt`.
2. Carregue as listas com `python manage.py importar_lexico`.
3. Para refazer a lista do corpus de exclusão a partir dos textos, rode
   `python manage.py limpar_corpus` e depois
   `python manage.py gerar_lista_corpus --ate 2019`. Os textos são do
   projeto de Jesus (2026).
4. Para uma análise idêntica a uma feita no site, também é necessário o
   conteúdo da lista de "não é neologismo" da equipe (`PalavraIgnorada`) na
   data da análise.
5. Os testes automatizados em `backend/detector/tests.py` documentam, com
   exemplos, o comportamento esperado de cada regra do filtro.
