# Neoscópio: descrição técnica do tratamento e do fluxo de dados pessoais

**Destinatários:** Comitês de Ética em Pesquisa da Universidade Federal do
Espírito Santo (UFES) e da Universidade Federal da Grande Dourados (UFGD).

**Responsáveis pelo tratamento (controladores):** Ana Maria Ribeiro de Jesus
e Bruno Oliveira Maroneze, coordenadores do projeto.

**Contato para assuntos de dados pessoais:** neoscopiolab@gmail.com

**Data deste documento:** 6 de dezembro de 2026. O documento descreve o
sistema na versão em produção nesta data.

---

## 1. Visão geral do site

O Neoscópio é um banco de neologismos do português brasileiro, mantido como
projeto de pesquisa da UFES em parceria com a UFGD. O site oferece quatro
recursos que envolvem dados de usuários:

1. **Sugestão de neologismos:** usuários com conta sugerem palavras novas,
   que a equipe avalia antes de publicar.
2. **Curtidas:** usuários marcam os verbetes e os textos do blog de que
   gostaram.
3. **Blog:** a equipe publica textos; usuários com conta podem comentar.
4. **Extrator de neologismos:** ferramenta que aponta, num texto enviado
   pelo usuário, palavras candidatas a neologismo.

A consulta ao acervo de verbetes e a leitura do blog são livres e não exigem
cadastro.

### 1.1. Infraestrutura

- O site e o banco de dados (PostgreSQL) ficam num único servidor virtual
  contratado da Hostinger, localizado em São Paulo (Brasil).
- Todo o acesso é feito por conexão cifrada (HTTPS).
- Os e-mails do sistema (confirmação de cadastro, redefinição de senha e
  avisos) são enviados pelo Gmail, do Google.
- O login com conta Google ou Facebook é opcional.
- Pode estar ativo um serviço de monitoramento de erros (Sentry). Ele está
  configurado para **não** receber dados pessoais: não recebe e-mails, nomes
  de usuário nem o conteúdo dos formulários enviados (o que impede, por
  exemplo, o envio de senhas digitadas).

---

## 2. Respostas às perguntas dos comitês

### 2.1. O cadastro exige confirmação do endereço de e-mail?

**Sim.** A confirmação é obrigatória. Ao se cadastrar, o usuário recebe um
e-mail com um link de confirmação e só consegue entrar no site depois de
abrir esse link. Se tentar entrar antes, o sistema recusa o acesso e reenvia
o link.

Detalhes:

- Cada e-mail só pode estar associado a uma conta.
- A troca do e-mail da conta também exige a confirmação do endereço novo.
- Quem entra com uma conta Google tem o e-mail considerado confirmado, porque
  o próprio Google já o verificou. No caso do Facebook, o e-mail precisa ser
  confirmado pelo Neoscópio.
- Usar um link de redefinição de senha, recebido no e-mail da conta, também
  vale como confirmação do endereço, já que demonstra o controle da caixa
  de e-mail.

### 2.2. A senha é armazenada com hash?

**Sim.** A senha nunca é armazenada em texto legível. O sistema usa o
mecanismo padrão do framework Django: **PBKDF2 com SHA-256**, com *salt*
aleatório por usuário e um número elevado de iterações (da ordem de um
milhão, definido pela versão do Django). O Argon2 não é usado.

Medidas complementares:

- Exigência de senha com tamanho mínimo, que não seja comum, que não seja só
  numérica e que não seja parecida com o nome de usuário ou o e-mail.
- Limite de tentativas de login, de cadastro e de pedidos de redefinição de
  senha, contra ataques de força bruta.
- O link de redefinição de senha expira em 2 horas.
- Redefinir a senha encerra as sessões e os acessos à API que estavam
  abertos.
- O cookie de sessão é inacessível ao JavaScript da página (*HttpOnly*) e só
  trafega por HTTPS.

Ninguém da equipe, nem os administradores do sistema, consegue ler a senha
de um usuário.

### 2.3. O usuário pode excluir a própria conta diretamente pelo site?

**Não.** Atualmente não há um botão de autoexclusão. A exclusão é feita
mediante pedido:

1. O usuário escreve para o e-mail de contato do projeto, a partir do
   e-mail cadastrado na conta (o que confirma a titularidade).
2. Um administrador executa no servidor o procedimento de anonimização
   descrito na seção 2.4.
3. O prazo de resposta informado na Política de Privacidade é de até
   15 dias.

O usuário pode, por conta própria e a qualquer momento, sem pedir à equipe:

- alterar o nome exibido no perfil;
- desfazer curtidas;
- apagar os próprios comentários do blog;
- apagar as análises de arquivo e as fichas pessoais do extrator;
- desfazer as marcações de "não é neologismo" que fez no extrator;
- alterar ou apagar uma sugestão de neologismo enquanto ela ainda não foi
  aprovada.

**Por que a exclusão é feita por anonimização.** Os neologismos sugeridos
passam a integrar o acervo de pesquisa do projeto (conforme os Termos de
Uso). Por isso o banco de dados impede que uma conta com sugestões seja
apagada por completo: se isso acontecesse, os verbetes seriam apagados
junto. Em vez de apagar o registro, o sistema remove tudo o que identifica a
pessoa e desativa a conta de forma definitiva.

### 2.4. O que acontece com os dados quando a conta é excluída?

O procedimento de exclusão é executado de uma só vez, de forma atômica (ou
tudo é feito, ou nada é alterado).

| Dado | O que acontece |
|---|---|
| Nome de usuário | Substituído por `anonimo-<número>`, sem relação com a pessoa. |
| Nome e sobrenome | Apagados. |
| E-mail | Apagado, assim como o histórico de endereços confirmados. |
| Senha | Invalidada: a conta não aceita mais nenhuma senha. |
| Vínculo com Google/Facebook | Apagado. |
| Chaves de acesso à API | Apagadas. |
| Situação da conta | Desativada de forma permanente, sem permissões. |
| **Sugestões de neologismos** | **Mantidas** no acervo, ligadas apenas à conta anonimizada. Não há mais como saber quem as enviou. Os verbetes publicados nunca exibiram o nome de quem os sugeriu. |
| **Comentários no blog** | **Apagados.** |
| **Curtidas** (verbetes e blog) | **Apagadas.** Os totais de curtidas dos verbetes e textos diminuem de acordo. |
| **Resultados anteriores do extrator**: análises de arquivo (CSV) | **Apagados.** |
| **Resultados anteriores do extrator**: fichas pessoais | **Apagadas.** |
| Resultados do extrator: análise de texto colado | Nunca é guardada como registro permanente (ver seção 3.4). |
| Marcações de "não é neologismo" feitas pelo usuário | **Mantidas**, ligadas à conta anonimizada. São usadas apenas de forma agregada (contagem de quantas pessoas descartaram cada palavra) e não identificam ninguém. |

**Cópias de segurança.** O banco de dados tem uma cópia de segurança diária,
e cada cópia é apagada após 14 dias. Por isso, os dados de uma conta
anonimizada ainda podem existir nas cópias feitas antes da anonimização, por
até 14 dias. Essas cópias só são usadas para recuperar o sistema em caso de
falha.

### 2.5. O sistema registra a data de criação da conta e o último acesso?

**Sim, as duas.** São campos padrão do Django:

- **data de criação da conta** (data e hora do cadastro), exibida à equipe
  no painel de administração de usuários;
- **último acesso** (data e hora do login mais recente), atualizado a cada
  login.

Esses dados servem à administração do site (por exemplo, identificar contas
criadas em massa ou inativas). Não são usados em pesquisa e não aparecem para
outros usuários. Na anonimização, as duas datas permanecem na conta
anonimizada, que já não identifica ninguém.

O sistema registra ainda a data de envio de cada sugestão, de cada
comentário, de cada análise do extrator e de cada ficha pessoal.

---

## 3. Funcionamento dos recursos

### 3.1. Cadastro e conta

**Dados coletados no cadastro:** nome de usuário, e-mail e senha. O nome e o
sobrenome são opcionais e podem ser preenchidos no perfil.

**Login com Google ou Facebook (opcional):** o site recebe do provedor apenas
o nome, o e-mail e o identificador da conta. O site não guarda as chaves de
acesso do provedor (não consegue agir em nome do usuário no Google ou no
Facebook).

**Papéis:**

- *Usuário:* sugere neologismos, curte, comenta e usa o extrator.
- *Pesquisador:* membro da equipe; além do acima, escreve no blog e acessa as
  ferramentas internas do extrator.
- *Administrador:* membro da equipe que modera as sugestões e gerencia as
  contas.

**O que a equipe vê de cada conta, no painel:** nome de usuário, e-mail,
situação da confirmação do e-mail, data de cadastro e papel. A equipe pode
desativar e reativar contas.

### 3.2. Sugestões de neologismos

1. O usuário logado preenche um formulário com: a palavra, a classe
   gramatical, a definição e, opcionalmente, exemplos de uso (citação, fonte
   e link) e etiquetas temáticas.
2. A sugestão é gravada com a situação **pendente** e fica ligada à conta de
   quem a enviou.
3. Um administrador avalia a sugestão e a **aprova** (o verbete passa a ser
   público) ou a **rejeita**, com uma justificativa.
4. O usuário recebe um e-mail com o resultado e acompanha as próprias
   sugestões na página "Minhas palavras".

**Visibilidade:** os verbetes publicados **não** mostram quem os sugeriu. O
vínculo entre a sugestão e a conta só é visível para a equipe e serve à
moderação, ao contato sobre a sugestão e à prevenção de abusos.

**Limite de uso:** até 30 sugestões por hora por conta.

### 3.3. Curtidas

- **Verbetes:** só usuários logados curtem. A curtida fica ligada à conta,
  para que o site mostre ao usuário o que ele já curtiu. Publicamente
  aparece apenas o total de curtidas de cada verbete.
- **Textos do blog:** qualquer pessoa curte.
  - Quem está logado curte pela conta.
  - Quem não está logado recebe um *cookie de visitante*: um código
    aleatório, sem nenhum dado pessoal, válido por até dois anos. A curtida
    fica ligada a esse código, e não a uma pessoa. Apagar o cookie no
    navegador desfaz o vínculo; a curtida continua contada no total.
- Uma segunda curtida no mesmo item desfaz a primeira.
- As curtidas **não são usadas em pesquisa**; servem apenas ao funcionamento
  do recurso.
- **Limite de uso:** até 120 curtidas por minuto.

### 3.4. Extrator de neologismos

O extrator recebe um texto e aponta as palavras que podem ser neologismos.
Só usuários com conta o utilizam.

**Como funciona a análise:**

1. Um analisador linguístico automático (a biblioteca spaCy, executada no
   próprio servidor, sem envio do texto a serviços externos) separa o texto
   em palavras e identifica a classe gramatical de cada uma. Só substantivos,
   adjetivos e verbos são considerados; nomes próprios são descartados.
2. Cada palavra é procurada num **corpus de exclusão**: uma lista de
   palavras do português (lista do IME-USP) e palavras frequentes em textos
   publicados até 2021 (Corpus Carolina e matérias dos portais Veja e Terra).
3. O que não aparece no corpus de exclusão é apresentado como **candidato**,
   com informações complementares: se a palavra já está no Neoscópio, se
   consta no Vocabulário Ortográfico (VOLP) da Academia Brasileira de Letras
   e se tem ocorrências raras no corpus de exclusão.
4. A decisão sobre o que é de fato neologismo cabe sempre ao pesquisador. O
   método está descrito em detalhe em `docs/metodo-extrator.md`.

**Transmissão:** o texto colado e o arquivo TXT são enviados ao servidor por
HTTPS, como todo o tráfego do site. O texto não passa por nenhum serviço
externo: a análise é feita inteiramente no servidor do projeto.

**Modalidades e tratamento do texto enviado:**

| Modalidade | Tamanho | O que é guardado | Por quanto tempo |
|---|---|---|---|
| Texto colado na página | até 20 mil caracteres | O texto fica apenas na sessão do usuário, para que a página possa ser refeita (por exemplo, ao descartar um candidato). O resultado é calculado na hora e não é gravado. | Até o usuário sair da conta ou a sessão expirar (no máximo duas semanas). |
| Arquivo TXT | até 300 mil caracteres | O texto fica guardado só enquanto aguarda na fila. Depois do processamento, o texto é apagado e resta apenas a planilha (CSV) com os candidatos. O usuário recebe um e-mail quando ela fica pronta. | O CSV é apagado automaticamente após **30 dias**, ou antes, se o usuário o apagar. |

**Fichas pessoais:** o usuário pode guardar candidatos numa lista própria
(palavra, classe gramatical, processo de formação, definição, abonação e
fonte), que só ele vê e pode baixar em planilha. As fichas ficam guardadas
até o usuário apagá-las ou a conta ser excluída. Uma ficha só vira sugestão
de neologismo para o acervo se o usuário escolher enviá-la, pelo fluxo
normal de sugestão (seção 3.2).

**Marcação "não é neologismo":**

- Quando um usuário comum marca um candidato com "não é neologismo", a
  palavra deixa de aparecer **apenas nas análises dele**. Ele pode desfazer
  a marcação a qualquer momento.
- Quando três ou mais pessoas marcam a mesma palavra, ela aparece para a
  equipe como sugestão de inclusão no corpus de exclusão. A equipe vê
  **apenas a palavra e o número de marcações**, não quem as fez.
- Quando um membro da equipe marca uma palavra, ela deixa de aparecer como
  candidato para todos os usuários.

**Uso dos textos:** os textos enviados ao extrator servem apenas para gerar
a análise pedida. A equipe não os lê, não os reúne em corpus e não os usa
para nenhum outro fim.

**Limite de uso:** até 60 análises por hora por conta e até 3 arquivos na
fila ao mesmo tempo.

### 3.5. Blog

- Só a equipe (pesquisadores e administradores) escreve textos. O nome do
  autor aparece em cada texto.
- Usuários logados podem comentar. **Os comentários são públicos** e
  aparecem com o nome do perfil ou, se ele não tiver sido preenchido, com o
  nome de usuário.
- O autor de um comentário pode apagá-lo; a equipe também pode apagar
  comentários (moderação).
- As imagens dos textos do blog, enviadas pela equipe, são reprocessadas ao
  serem gravadas, o que descarta os metadados embutidos no arquivo, como a
  localização GPS de fotos de celular.
- O site conta o número de visualizações de cada texto, sem registrar quem
  o visualizou.
- **Limite de uso:** até 20 comentários por hora por conta.

---

## 4. Dados técnicos de acesso

- **Endereço IP:** os servidores web registram, em seus registros de acesso,
  o endereço IP, a data e a hora e a página acessada, como em qualquer site.
  Esses registros servem à segurança e à investigação de falhas. O IP também
  é usado, de forma temporária, para limitar tentativas repetidas de quem
  não está logado; nesse caso, ele fica guardado por no máximo uma hora.
- **Cookies:** o site usa apenas três cookies, todos necessários ao
  funcionamento: o de sessão (mantém o usuário conectado), o de segurança
  dos formulários (CSRF) e o de visitante (curtidas no blog sem conta). Não
  há cookies de publicidade nem de estatísticas de acesso.
- **Fontes tipográficas:** são servidas pelo próprio site. O navegador do
  visitante não faz requisições a serviços externos de fontes (como o Google
  Fonts) e, portanto, o IP não é repassado a eles.

---

## 5. Resumo do fluxo de dados

```
Usuário
  │
  ├─ Cadastro ───────► Banco de dados (nome de usuário, e-mail, hash da senha,
  │                     data de cadastro, último acesso)
  │                     └─► Gmail: e-mail de confirmação
  │
  ├─ Login Google/Facebook (opcional) ──► recebe nome e e-mail do provedor
  │
  ├─ Sugestão de neologismo ──► Banco de dados (pendente)
  │                              └─► Moderação pela equipe ──► publicado sem
  │                                  identificar o autor
  │                              └─► Gmail: aviso de aprovação ou rejeição
  │
  ├─ Curtida ─────────► Banco de dados (ligada à conta ou ao cookie de visitante)
  │
  ├─ Comentário no blog ──► Banco de dados ──► exibido publicamente com o nome
  │
  └─ Extrator
       ├─ texto colado ──► sessão do usuário ──► resultado na tela (não gravado)
       └─ arquivo TXT ───► fila ──► processamento ──► texto apagado
                                                     └─► CSV (apagado em 30 dias)
                                                     └─► Gmail: aviso de conclusão
```

Todos os dados ficam no servidor da Hostinger, no Brasil. Saem dele apenas:
os e-mails enviados pelo Gmail; a comunicação com o Google ou o Facebook,
quando o usuário escolhe entrar por eles; e, se ativado, os relatórios de
erro do Sentry, sem dados pessoais.

---

## 6. Quadro-resumo de retenção

| Dado | Prazo de guarda |
|---|---|
| Dados da conta | Enquanto a conta existir; anonimizados a pedido. |
| Sugestões de neologismos | Permanentes (acervo de pesquisa); desvinculadas da pessoa na exclusão da conta. |
| Comentários e curtidas | Até o usuário apagá-los ou a conta ser excluída. |
| Texto colado no extrator | Até o fim da sessão (no máximo duas semanas). |
| Texto de arquivo enviado ao extrator | Até o fim do processamento. |
| Resultado (CSV) de arquivo do extrator | 30 dias, ou até o usuário apagá-lo. |
| Fichas pessoais do extrator | Até o usuário apagá-las ou a conta ser excluída. |
| Marcações "não é neologismo" | Até o usuário desfazê-las; mantidas sem identificação na exclusão da conta. |
| IP usado para limitar tentativas | No máximo uma hora. |
| Cópias de segurança do banco | 14 dias. |
