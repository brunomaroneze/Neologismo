# Versionamento e DOI

O Neoscópio é citado em trabalhos acadêmicos, então cada versão precisa de um
número estável e de um DOI. O número vem de uma tag no git; o DOI vem do
[Zenodo](https://zenodo.org), que arquiva cada versão publicada no GitHub.

## Numeração

[Versionamento Semântico](https://semver.org/lang/pt-BR/): `MAIOR.MENOR.CORREÇÃO`.

| Mudou… | Sobe | Exemplo |
|---|---|---|
| Algo que quebra quem usa o site ou a API (URL que some, campo da API removido, mudança no formato dos dados exportados) | MAIOR | 1.4.2 → 2.0.0 |
| Funcionalidade nova, sem quebrar nada | MENOR | 1.4.2 → 1.5.0 |
| Só correção de bug ou de texto | CORREÇÃO | 1.4.2 → 1.4.3 |

- **1.0.0** é a versão que entra em www.neoscopio.com.br. Antes disso não há
  versão numerada: o site em teste mostra "Versão de desenvolvimento".
- O conteúdo do banco (os verbetes) não é versionado por aqui: entrar uma
  palavra nova não muda a versão do site.

## Onde a versão aparece

- **Rodapé de todas as páginas:** `Versão 1.0.0 · DOI: 10.5281/zenodo.…`. Fora
  de uma tag aparece `Versão de desenvolvimento (develop · abc1234)`.
- **`/api/health/`:** campos `versao` e `commit`, para conferir de fora o que
  subiu.

A versão não é escrita em nenhum arquivo do código: o pipeline de entrega
(`.github/workflows/cd.yml`) passa a tag e o commit para a imagem Docker como
build-args (`VERSAO`, `COMMIT`).

## Como lançar uma versão

1. Na `main`, com tudo que entra na versão já mesclado, mova as entradas de
   **Não lançado** do [CHANGELOG.md](../CHANGELOG.md) para uma seção nova com
   o número e a data (`## [1.0.0] - 2027-01-15`) e faça o commit.
2. Crie e envie a tag anotada:

   ```bash
   git tag -a v1.0.0 -m "Neoscópio 1.0.0"
   git push origin v1.0.0
   ```

3. A **Entrega** roda inteira para a tag: CI, imagem (`ghcr.io/…:1.0.0`),
   deploy, verificação e, por último, o job **Publicar versão**, que cria o
   Release `v1.0.0` no GitHub com as notas geradas a partir dos PRs.
4. O Zenodo percebe o Release e arquiva a versão em alguns minutos, com um
   DOI só dela.

Push na `main` ou na `develop` não publica no site: só a tag (ou um disparo à
mão da Entrega) muda o que está no ar.

Se algum passo da Entrega falhar, o Release não é criado e o Zenodo não
arquiva nada: corrija, apague a tag (`git push --delete origin v1.0.0`;
`git tag -d v1.0.0`) e crie de novo.

## Ligar o Zenodo (uma vez só)

Precisa ser feito pelo dono do repositório no GitHub (brunomaroneze).

1. Entrar em <https://zenodo.org> com **Log in with GitHub**.
2. Em **Account › GitHub**, clicar em **Sync now** e ligar a chave do
   repositório `brunomaroneze/Neologismo`.
3. Lançar a 1.0.0 como descrito acima. **Releases anteriores à integração não
   são arquivados**, então ligue o Zenodo antes de criar a tag.
4. Na página do registro no Zenodo, copiar o **concept DOI** ("Cite all
   versions"). Ele aponta sempre para a versão mais nova; cada versão também
   tem um DOI próprio, para quem precisar citar uma específica.
5. Com o concept DOI em mãos:
   - descomentar e preencher `doi:` no [CITATION.cff](../CITATION.cff);
   - acrescentar o selo no README:
     `[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.XXXXXXX.svg)](https://doi.org/10.5281/zenodo.XXXXXXX)`;
   - definir `DOI=10.5281/zenodo.XXXXXXX` no `.env` da VPS e rodar a Entrega
     de novo à mão, escolhendo a tag `v1.0.0` (e não a `main`, que poria no
     ar uma versão de desenvolvimento), para o DOI aparecer no rodapé.

Os autores, o título e o resumo do registro no Zenodo vêm do
[CITATION.cff](../CITATION.cff). Revise-o antes da primeira versão: a lista de
autores e a licença são decisões da coordenação do projeto.
