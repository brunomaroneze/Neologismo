# Histórico de versões

Todas as mudanças relevantes do Neoscópio ficam registradas aqui. O formato
segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e a
numeração segue o [Versionamento Semântico](https://semver.org/lang/pt-BR/).
Como lançar uma versão: [docs/VERSIONAMENTO.md](docs/VERSIONAMENTO.md).

## [Não lançado]

### Adicionado

- DOI do Zenodo no `CITATION.cff` e no README.
- João Victor C. Ifran entre os autores do `CITATION.cff`.

## [1.0.0] - 2026-12-31

Primeira versão numerada, no ar em www.neoscopio.com.br.

### Adicionado

- Versão e DOI no rodapé do site e no `/api/health/`.
- Publicação automática do Release no GitHub a cada tag `v*`, que o Zenodo
  arquiva com um DOI.
- Metadados de citação em `CITATION.cff`, com afiliação dos autores.
- Licenças: código sob a AGPL-3.0 (arquivo `LICENSE`), textos e verbetes sob
  a CC BY 4.0. O rodapé passa a indicar as duas e a trazer o link para o
  código-fonte.

### Alterado

- As fontes (Newsreader e Source Sans 3) passam a ser servidas pelo próprio
  site, e não mais pelo Google Fonts: o IP dos visitantes deixa de ser
  enviado ao Google. A política de privacidade foi atualizada.
- Equipe: funções atualizadas e instituição de cada integrante.
- Só as tags `v*` (ou um disparo à mão) publicam no site; push na `main` e na
  `develop` não altera mais o que está no ar.
