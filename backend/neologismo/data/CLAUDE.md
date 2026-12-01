# CLAUDE.md — Projeto VOLP→RDF e ontologia de Morfologia Construcional (CxM)

## Sobre o usuário e como trabalhar
- Bruno, professor de Linguística na UFGD (lexicografia, terminologia, neologia, grafos de conhecimento). **Responda sempre em português.**
- Prefere **linha de comando** e scripts Python; **não usa Protégé**. Reasoners via ROBOT.
- Diz estar se perdendo com a complexidade da ontologia: respostas **focadas e simples**, uma decisão por vez, sem multiplicar propriedades novas sem necessidade.
- Dados e análises linguísticas são dele: proponha, mas as decisões teóricas são dele (marque `cxm:ToValidate`).
- Não edite os arquivos originais dele sem avisar; gere cópias ou mostre o diff.

## Projeto A — VOLP em OntoLex-Lemon (`volp2ttl.py`)
Converter a lista do VOLP (CSV `palavra,descrição`) em RDF OntoLex-Lemon, com URI numérico persistente por lema (estilo LiLa), para integrar com o DicBio e servir de filtro a um detector de neologismos para o português.

Arquivos: `volp2ttl.py` (v2), `ontovolp-vocab.ttl`, `teste.csv`, `teste.ttl`, `revisao.csv` (linhas que exigem revisão humana).

Decisões já tomadas:
- Um `ontolex:LexicalEntry` por lema (`ontolex:Word`; `ontolex:MultiwordExpression` com **w minúsculo** para locuções). Sem classe `VolpEntry`.
- Léxico: `lime:Lexicon` com `lime:language "pt"` e `dct:language` (não existe `ontolex:language`).
- Classe gramatical com LexInfo 3.0 (`lexinfo:partOfSpeech`), gênero e número com `lexinfo:gender` / `lexinfo:number`.
- `ontolex:canonicalForm` + `ontolex:otherForm` (flexões). Ortoépia fica na `ontolex:Form`: `ontovolp:stressedVowelQuality` (aberta/fechada), `ontovolp:volpNotation`, `ontovolp:xRealization` (cs/ss/z), `ontovolp:uPronounced` (ü).
- Plurais deduzidos levam `ontovolp:writtenRepInferred true`.
- "cf." → `ontovolp:confer` (parônimos/homônimos); "s.f. de X" → `ontovolp:feminineOf`; língua de origem → `ontovolp:sourceLanguage` (Lexvo); glosa entre aspas → `ontovolp:gloss`.
- O que não for reconhecido vai para `ontovolp:unparsed` + `ontovolp:needsReview` e para `revisao.csv`.
- Pendente: rodar no VOLP completo e revisar `revisao.csv`; definir namespace/URI persistente definitivo (provisório: `https://ontologiavolp.fflch.usp.br/def/`; hospedagem FFLCH-USP).

## Projeto B — Ontologia de Morfologia Construcional (CxM)
Arquivos (Turtle): `cxm_vocab.ttl` (vocabulário `cxm:`), `cxm_esquemas.ttl` (esquemas, variáveis, afixos), `cxm_dados.ttl` (construtos/neologismos e palavras-base). Prefixos: `cxm:` = `http://example.org/cxm#`, `:` = `http://example.org/cxm/data#` (provisórios). O vocabulário importa OntoLex.

Objetivo final: **site com grafo interativo** (clicar num neologismo → esquemas que ele instancia e palavras relacionadas). Plano: exportar JSON a partir dos .ttl (rdflib) e renderizar com Cytoscape.js numa página estática.

### Modelo
- `cxm:ConstructionSchema`: tem `formTemplate`, `meaningGloss` (ambos `@pt`), `hasVariable`, `paradigmBasis`, `subschemaOf` (herança por default), `analysisStatus`.
- Subesquema liga suas variáveis ao pai por `cxm:refinesVariable` **ou** por `cxm:unification` (com `fillerSchema`/`filledVariable`). **Cada esquema tem a sua variável**; nunca compartilhar a mesma `cxm:Variable` entre esquemas.
- `cxm:Construct` (palavra analisada) `cxm:instantiates` um esquema e tem `cxm:binding` (`ofVariable`, `value`, opcional `realizedBy`).
- `realizedBy` é uma forma **não canônica** (`ontolex:otherForm`, classe `cxm:TruncatedForm`) da base. Não há "radical" separado na teoria: truncamentos são formas da própria base (ex.: `constitu-` de constituição, `tarif-` de tarifa).
- Afixos: `a ontolex:Affix` + `cxm:exponent` **apenas no esquema específico**; os gerais são alcançados por `cxm:participatesIn` (inferida pela cadeia `participatesIn ∘ subschemaOf`). Nesta teoria, "Affix" é usado em sentido amplo: afixos, radicais e elementos de composição presos (matr-, hom-, su-).
- Motivação: `cxm:boundValue` e `cxm:motivatedBy` são inferidas do binding. Só asserir `cxm:analogicalModel` (modelo pontual, ex.: promessômetro←termômetro) ou `cxm:fixedElement` quando não derivável. **O paradigma como modelo analógico é o `paradigmBasis` do esquema instanciado.**
- Coindexação: `cxm:Index` + `cxm:coindexedWith` em **todas** as variáveis envolvidas (ex.: `co_mescla_ref` em `var_mescla_x` e `var_mescla_y`).
- `cxm:analysisStatus`: lista fechada SKOS (`ToValidate`, `Validated`, `Controversial`, `Rejected`). `semanticType` é texto livre `@pt`.
- Segmentação fluida (ex.: o F de "tariflávio" é de *tarif-* e de *Flávio*): sem estrutura nova; registrar as formas realizadas e deixar a sobreposição ser derivada comparando as strings.
- `cxm:sisterSchema`: **deve ser derivada**, não escrita à mão (dois subesquemas do mesmo pai direto). Regra em `cxm_regras.ru`, aplicada antes do reasoner. Exceção pendente: `SC_er` ↔ `SC_eiro_profissional` (relação paradigmática declarada, sem pai comum). Considerar tornar `subschemaOf` não transitiva.

### Decisões recentes de conteúdo
- `-eiro` dividido em `SC_eiro_geral` e `SC_eiro_profissional` (subesquema; variável `var_eiro_prof_x` refina `var_eiro_x`).
- `[x]ificação` tem o `-i-` no template; afixo `-ificação` declarado.
- `-cídio`: `SC_cidio` é o geral (x = entidade-alvo/vítima; inclui genocídio, com *-o-*); `SC_icidio` (`[[x]icídio]N`) é subesquema para elementos de composição latinos ligados por *-i-* (matricídio, fratricídio, homicídio, suicídio, constituicídio). Afixo `:icidio`.
- O x do -cídio é a **vítima**, não o agente.

## Ferramentas: `roda_reasoner.py` (ROBOT)
```
python roda_reasoner.py --baixar-robot --ontolex ontolex.ttl --reasoner todos --derivar-irmaos
```
Requisitos: Java ≥ 11; `robot.jar` (`--robot`, `ROBOT_JAR` ou `--baixar-robot`); cópia local de `ontolex.ttl` oficial (`--ontolex`) se o `owl:imports` não resolver. Passos: mescla → regras SPARQL → 8 verificações SPARQL (no grafo asserido) → reasoner (HermiT padrão; ELK não infere relações entre indivíduos). Saída em `saida_reasoner/`; código 0 = ok, 1 = problemas, 2 = ambiente.

Por que as verificações SPARQL: em OWL (mundo aberto), domínio/imagem "promovem" referências quebradas a esquemas válidos, então o reasoner **não** acusa um esquema inexistente. As consultas pegam: esquema não declarado, variável sem tipo/rótulo, variável compartilhada, subesquema sem ligação de variável, binding de variável alheia, `realizedBy` sem `otherForm`, esquema sem template/glosa `@pt`, status como literal.

Estado atual dos dados: as 8 verificações passam; HermiT consistente, sem classes insatisfatíveis. (Testado com uma versão mínima do OntoLex; refazer com o `ontolex.ttl` oficial.)

## Próximos passos
1. Rodar `roda_reasoner.py` com o OntoLex oficial e conferir o resultado.
2. Revisar a pendência `SC_er` ↔ `SC_eiro_profissional` e decidir sobre `subschemaOf` transitiva.
3. Decidir se cria `cxm:BoundRoot ⊑ ontolex:Affix` (só se for preciso filtrar radicais); por ora, comentário no vocabulário.
4. **Visualização**: script Python `.ttl` → JSON (nós: neologismos, palavras-base, esquemas, afixos; arestas: `instantiates`, `boundValue`, `subschemaOf`, `exponent`, `paradigmBasis`) + página Cytoscape.js com clique no neologismo.
5. Fluxo planejado com LLM: o modelo **propõe** análises (esquema, bindings) com `analysisStatus ToValidate`; o humano valida.
6. Rodar o `volp2ttl.py` no VOLP inteiro e ligar os lemas aos `ontolex:Word` do CxM (mesmo URI).
7. Opcional: shapes SHACL como alternativa às consultas SPARQL.
