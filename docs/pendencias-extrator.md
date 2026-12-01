# Extrator de neologismos: pendências

Lista do que ficou para depois do lançamento do extrator (novembro de 2026).
Ao concluir um item, marque-o e anote a data e o PR. O método em uso está
descrito em [metodo-extrator.md](metodo-extrator.md).

## Prioridade 1: classificador do processo de formação

O classificador foi retirado do extrator até ser revisto. O código está em
`backend/detector/classificador.py`; a avaliação que motivou a retirada está
na seção 4 do método.

- [ ] Juntar aos dados de treino as classificações dos estudantes do projeto,
      com registro de quem classificou e quando.
- [ ] Equilibrar as classes. Hoje 83% dos exemplos são de composição
      neoclássica, o tema do estudo de origem.
- [ ] Rever a tipologia (rótulos) com a equipe e documentar os critérios de
      classificação de cada processo.
- [ ] Medir a concordância entre anotadores (por exemplo, kappa) numa amostra
      classificada por duas pessoas.
- [ ] Rever as regras: a regra fixa de -ismo/-ista/-ização piora a acurácia
      geral, e os indicadores de prefixo ("co", "in", "re", "des") disparam em
      palavras não prefixadas.
- [ ] Incluir no repositório o script de avaliação (validação cruzada) e
      definir um patamar mínimo de desempenho para o classificador voltar.
- [ ] Decidir se o modelo deve ser congelado por versão (para
      replicabilidade), em vez de retreinado a cada 6 horas com os verbetes
      aprovados.
- [ ] Reativar no extrator (tela, CSV e formulário "Registrar").

## Prioridade 2: neologismos semânticos

- [ ] Montar um corpus de estudo (2020 em diante) grande o bastante: dezenas
      de milhões de palavras. O item da prioridade 3 ajuda a formá-lo.
- [ ] Treinar vetores de palavras (word2vec ou fastText) separadamente no
      corpus de exclusão e no de estudo, alinhar os dois espaços e ordenar as
      palavras pela mudança de vizinhança semântica.
- [ ] Rodar fora da VPS (computador da equipe) e importar só os resultados.
- [ ] Definir o fluxo de validação manual da lista ordenada.

## Prioridade 3: coleta contínua (RSS)

- [ ] Escolher os portais e blogs e conferir os termos de uso e o
      `robots.txt` de cada um.
- [ ] Robô diário: ler os feeds RSS, extrair só o texto da matéria (sem
      barras laterais nem "Mais lidas") e passar pelo extrator.
- [ ] Guardar, por candidato, a data e a fonte da primeira atestação, a frase
      e o link, sem guardar as matérias inteiras.
- [ ] Lote semanal para validação.
- [ ] Papel de "validador" para os estudantes no site, com cada candidato
      validado por duas pessoas, o que permite medir a concordância.

## Melhorias do filtro

- [ ] Palavras coladas sem maiúscula vindas de coleta ("melhorainda",
      "israelensesjornalistas"). Testar uma regra que só separe quando as
      duas partes estão no corpus de exclusão e o resultado não está, medindo
      antes quantos neologismos legítimos ela excluiria.
- [ ] Avisar a equipe de Ana Maria Ribeiro de Jesus sobre a contaminação do
      corpus de exclusão por barras laterais com textos recentes (seção 2.2
      do método) e, se possível, limpar o corpus e regenerar a lista com
      `gerar_lista_corpus`.
- [ ] Reavaliar o limite de 3 ocorrências (`MIN_OCORRENCIAS_CORPUS`) depois
      de alguns meses de validação, com os descartes da equipe como
      referência.
- [ ] Publicar periodicamente um instantâneo da lista de "não é neologismo"
      da equipe, para que análises antigas possam ser reproduzidas.

## Banco de neologismos

- [ ] Campo "Outras observações" no registro de verbetes (decidir se é
      público ou interno da equipe) e nas fichas pessoais.
- [ ] Levar o banco para RDF, integrado à ontologia da Morfologia
      Construcional (branch da ontologia). Antes de mexer no modelo do
      verbete, alinhar com esse branch para evitar conflitos de migração.

## Documentação

- [ ] Publicar a descrição do método (`metodo-extrator.md`) quando o
      classificador estiver revisto.
- [ ] Revisar a página "Como o extrator funciona" do site sempre que o filtro
      mudar.
