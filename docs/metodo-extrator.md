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
| Pacotes derivados (contagens por fonte e ano) | `backend/detector/derivados.py`, `backend/detector/management/commands/importar_carolina.py`, `backend/detector/management/commands/derivar_corpus.py` |
| Geração da lista do corpus de exclusão | `backend/detector/management/commands/gerar_lista_corpus.py` |
| Limiar do corpus de exclusão | `backend/detector/limiar.py` |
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

- **Textos:** textos publicados até 2021, com 1.303.752.140 palavras, de
  duas origens:
  - o **Corpus Carolina**, versão 2.0.1 (Crespo *et al.*, 2023), do LaViHD e
    do C4AI (USP), baixado do Hugging Face
    (`carolina-c4ai/corpus-carolina`, revisão `v2.0.1`). Entram os
    documentos datados até 2021: 1.242.061.573 palavras. Cada documento traz
    a sua licença, registrada no `licencas.tsv` de cada pacote;
  - matérias dos portais **Veja** (61.392.012 palavras, 2008 a 2021) e
    **Terra** (298.555 palavras, 2009 a 2021), coletadas no projeto de
    Jesus (2026). Os termos de uso desses portais permitem a pesquisa com
    dados derivados, mas não a guarda permanente dos textos: deles ficam só
    as contagens, e o texto completo é apagado depois de gerados os pacotes.

  Os outros cinco portais do corpus de Jesus (2026) (IstoÉ, Olhar Digital,
  G1, R7 e UOL) ficaram de fora até haver autorização. O corte em 2021
  acompanha a cobertura do Carolina; o período de estudo começa em 2022.

  > CRESPO, Maria Clara Ramos Morales *et al.* Carolina: a General Corpus of
  > Contemporary Brazilian Portuguese with Provenance, Typology and
  > Versioning Information. arXiv:2303.16098, 2023.

  | Fonte | Palavras |
  |---|---:|
  | Carolina: legislativo (LEG) | 540.674.685 |
  | Carolina: Wikipédia (WIK) | 388.704.515 |
  | Carolina: conjuntos de dados e outros corpora (DAT) | 194.109.494 |
  | Carolina: jurídico (JUD) | 103.222.359 |
  | Carolina: universitário (UNI) | 11.659.869 |
  | Carolina: redes sociais (SOC) | 3.102.980 |
  | Carolina: domínio público (PUB) | 587.671 |
  | Veja | 61.392.012 |
  | Terra | 298.555 |

- **Ano de cada texto:** no Carolina, a data de publicação registrada na
  descrição da fonte; sem ela, a data em que o documento foi baixado. Na
  Veja e no Terra, o ano do arquivo da coleta.
- **Arquivos:**
  - `corpus-exclusao.tsv.gz`, com 3.758.734 formas distintas. Para cada uma,
    registra o número de ocorrências e o primeiro ano em que aparece;
  - `corpus-exclusao-fontes.tsv`, com o número de palavras de cada fonte e
    ano. O limiar (abaixo) é calculado a partir do total desse arquivo.
- **Geração:** os textos não ficam no repositório. Cada fonte vira, por ano,
  um **pacote derivado** com as contagens de palavras
  (`backend/detector/derivados.py`):
  1. `python manage.py importar_carolina` lê os arquivos do Carolina na
     versão fixada e grava os pacotes de cada taxonomia e ano;
  2. `python manage.py limpar_corpus` e `python manage.py derivar_corpus
     VEJA` (e `TERRA`) geram os pacotes dos portais. A limpeza remove as
     frases repetidas dentro de cada site, mantendo a ocorrência mais antiga;
  3. `python manage.py gerar_lista_corpus --ate 2021` soma os pacotes até o
     corte.
  - A tokenização pega sequências de letras do português, com hífen interno
    ("ex-ministro"), e converte para minúsculas.
- **Uso:** o limiar é proporcional ao tamanho do córpus, **0,02 ocorrência
  por milhão de palavras** (uma a cada 50 milhões), arredondado
  (`MIN_POR_MILHAO`, em `backend/detector/limiar.py`). Com 1,3 bilhão de
  palavras, o limiar é de **26 ocorrências**:
  - formas com **26 ou mais** ocorrências entram no filtro (329.876 formas,
    parte delas também na lista do IME; com ela, o filtro tem 511.262
    formas);
  - formas com **1 a 25** ocorrências não filtram. O candidato aparece com a
    indicação "atestada N vezes no corpus de exclusão, desde ANO".
- **Justificativa do limite:** uma ocorrência isolada pode ser atestação
  precoce de uma palavra que só se difundiu depois. Exemplo: *agroboy*, que
  Jesus (2026) cita como neologismo, tem 4 ocorrências (a primeira na Veja,
  em 2016). Um limite fixo não serve para córpus de tamanhos diferentes: com
  as mesmas 3 ocorrências da lista anterior, o córpus atual (7,7 vezes maior
  e com registros técnicos, legislativos e jurídicos) excluiria 363 dos 609
  neologismos validados nos dados do projeto. Muitos são termos
  especializados já em uso antes de 2021 (*hidrofóbico*, *piezômetro*) ou
  palavras de textos legislativos (*bioeconomia*, *autocuidado*). Pelo
  critério lexicográfico não são neologismos, mas a sua difusão para o uso
  geral pode interessar, e por isso aparecem como "atestadas".

  O valor de 0,02 por milhão reproduz o limite da lista anterior (3
  ocorrências em 168 milhões de palavras) e se ajusta sozinho quando o
  córpus cresce. Efeito de cada limite nos 609 neologismos (141 deles não
  ocorrem no córpus):

  | Limite (ocorrências) | Neologismos excluídos |
  |---:|---:|
  | 1 | 468 |
  | 3 | 363 |
  | 10 | 240 |
  | **26 (0,02 por milhão)** | **157** |
  | 50 | 90 |
  | 100 | 49 |

- **Versão anterior:** até dezembro de 2026, a lista vinha dos textos
  jornalísticos de 2007 a 2019 dos sete portais do corpus de Jesus (2026),
  com 168.485.934 palavras e 704.962 formas, e o limite era de 3
  ocorrências (85 dos 609 neologismos excluídos).
- **Problema conhecido:** parte das páginas antigas dos portais foi coletada
  nos anos 2020 junto com as barras laterais ("Mais lidas", notícias
  relacionadas), e alguns documentos do Carolina têm data imprecisa. Por
  isso há menções isoladas a termos recentes em anos anteriores: "covid"
  aparece uma vez na Veja em 2010, 2011 e 2014. O efeito no filtro é nulo,
  mas o "desde ANO" de algumas palavras atestadas pode ser anterior ao real.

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
IME, palavras do corpus de exclusão que alcançam o limiar da seção 2.2,
lista da equipe) nem na lista pessoal de quem faz a análise.

### 3.7. Agrupamento e informações adicionais

- Os candidatos são agrupados pela forma normalizada. Para cada um,
  registram-se o número de ocorrências no texto, a classe gramatical da
  primeira ocorrência, o lema e todas as frases distintas em que aparece.
- Três informações acompanham o candidato, sem excluí-lo. Cada uma é
  conferida com as formas da seção 3.6:
  - **atestada no corpus de exclusão:** número de ocorrências (abaixo do
    limiar) e primeiro ano;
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
- `corpus_exclusao_ocorrencias` (0 se não atestada; abaixo do limiar)
- `corpus_exclusao_desde` (primeiro ano)
- `sentenca` (a palavra aparece entre `< >`)

Células que começam com =, +, -, @, tabulação ou retorno de carro recebem
um apóstrofo inicial, para não serem lidas como fórmula em planilhas.

### 3.9. Comportamento num texto real

O extrator foi rodado, com as listas reais carregadas no banco (ainda com
a lista anterior do corpus de exclusão, de sete portais até 2019), nos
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
3. Para refazer a lista do corpus de exclusão, rode
   `python manage.py importar_carolina` (baixa o Carolina 2.0.1 do Hugging
   Face, cerca de 3 GB) e `python manage.py gerar_lista_corpus --ate 2021`.
   Os pacotes da Veja e do Terra vêm de textos do projeto de Jesus (2026),
   que não podem ser redistribuídos; sem eles, a lista sai só com o
   Carolina.
4. Para uma análise idêntica a uma feita no site, também é necessário o
   conteúdo da lista de "não é neologismo" da equipe (`PalavraIgnorada`) na
   data da análise.
5. Os testes automatizados em `backend/detector/tests.py` documentam, com
   exemplos, o comportamento esperado de cada regra do filtro.
