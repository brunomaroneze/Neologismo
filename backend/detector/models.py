from django.conf import settings
from django.db import models

# A partir de quantas ocorrências no corpus de exclusão (2007-2019) a palavra
# é excluída. Abaixo disso, o candidato aparece com a indicação de atestação.
MIN_OCORRENCIAS_CORPUS = 3


class PalavraLexico(models.Model):
    """Palavra do corpus de exclusão: o que está aqui não é candidato.

    Junta a lista do IME-USP (detector/dados/ime-usp.txt.gz) e as palavras com
    pelo menos MIN_OCORRENCIAS_CORPUS ocorrências no corpus de exclusão
    (detector/dados/corpus-exclusao.tsv.gz). Carregada pelo importar_lexico.
    """

    palavra = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = 'palavra do corpus de exclusão'
        verbose_name_plural = 'palavras do corpus de exclusão'

    def __str__(self):
        return self.palavra


class PalavraAtestada(models.Model):
    """Palavra rara no corpus de exclusão (menos de MIN_OCORRENCIAS_CORPUS).

    Não filtra: uma ou duas ocorrências entre 2007 e 2019 podem ser atestações
    isoladas de um neologismo que só se difundiu depois (ou texto recente que
    entrou por engano no corpus). O candidato aparece com a indicação
    "atestada N vezes no corpus de exclusão, desde ANO".
    """

    palavra = models.CharField(max_length=100, unique=True)
    ocorrencias = models.PositiveIntegerField()
    primeiro_ano = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = 'palavra rara do corpus de exclusão'
        verbose_name_plural = 'palavras raras do corpus de exclusão'

    def __str__(self):
        return self.palavra


class PalavraVolp(models.Model):
    """Palavra registrada no VOLP da ABL (lemas e gentílicos dos topônimos).

    Não filtra: a ABL vem incorporando neologismos recentes ao VOLP, então o
    candidato continua aparecendo, só com a indicação "consta no VOLP".
    Carregada de detector/dados/volp.txt.gz pelo comando importar_lexico.
    """

    palavra = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = 'palavra do VOLP'
        verbose_name_plural = 'palavras do VOLP'

    def __str__(self):
        return self.palavra


class PalavraIgnorada(models.Model):
    """Palavra que a equipe marcou como "não é neologismo", para todos.

    Some das próximas análises de qualquer usuário, sem mexer no léxico
    original. Só moderadores e administradores gravam aqui; o que um usuário
    comum descarta vai para PalavraDescartada.
    """

    EQUIPE = 'equipe'
    SUGESTAO = 'sugestao'
    ORIGENS = [
        (EQUIPE, 'Marcada pela equipe'),
        (SUGESTAO, 'Sugestão dos usuários confirmada'),
    ]

    palavra = models.CharField(max_length=100, unique=True)
    origem = models.CharField(max_length=10, choices=ORIGENS, default=EQUIPE)
    marcada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['palavra']
        verbose_name = 'palavra ignorada'
        verbose_name_plural = 'palavras ignoradas'

    def __str__(self):
        return self.palavra


class PalavraDescartada(models.Model):
    """Palavra que um usuário comum descartou: some só das análises dele.

    Quando várias pessoas descartam a mesma palavra, ela aparece no painel
    como sugestão. `revisada` marca os descartes que a equipe já avaliou e
    manteve como candidato, para a sugestão não voltar sozinha.
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='palavras_descartadas',
    )
    palavra = models.CharField(max_length=100)
    criada_em = models.DateTimeField(auto_now_add=True)
    revisada = models.BooleanField(default=False)

    class Meta:
        ordering = ['palavra']
        constraints = [
            models.UniqueConstraint(
                fields=['usuario', 'palavra'], name='descarte_unico_por_usuario',
            ),
        ]
        verbose_name = 'palavra descartada'
        verbose_name_plural = 'palavras descartadas'

    def __str__(self):
        return f'{self.palavra} ({self.usuario})'


class AnaliseArquivo(models.Model):
    """Arquivo TXT enviado ao extrator, processado em segundo plano.

    O texto fica guardado só até o processamento; depois resta o CSV, que o
    dono baixa e que é apagado após DIAS_GUARDADA dias.
    """

    PENDENTE = 'pendente'
    PROCESSANDO = 'processando'
    CONCLUIDA = 'concluida'
    ERRO = 'erro'
    SITUACOES = [
        (PENDENTE, 'Na fila'),
        (PROCESSANDO, 'Em processamento'),
        (CONCLUIDA, 'Concluída'),
        (ERRO, 'Erro'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='analises_arquivo',
    )
    nome_arquivo = models.CharField(max_length=200)
    texto = models.TextField(blank=True)
    situacao = models.CharField(max_length=12, choices=SITUACOES, default=PENDENTE, db_index=True)
    tentativas = models.PositiveSmallIntegerField(default=0)
    total_palavras = models.PositiveIntegerField(default=0)
    total_candidatos = models.PositiveIntegerField(default=0)
    csv = models.TextField(blank=True)
    erro = models.CharField(max_length=300, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    concluida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-criada_em']
        verbose_name = 'análise de arquivo'
        verbose_name_plural = 'análises de arquivo'

    def __str__(self):
        return f'{self.nome_arquivo} ({self.get_situacao_display()})'

    @property
    def nome_csv(self):
        base = self.nome_arquivo.rsplit('.', 1)[0] or 'analise'
        return f'neologismos_{base}.csv'


class FichaPessoal(models.Model):
    """Candidato que um usuário guardou na lista própria, a partir do extrator.

    Não entra no banco do Neoscópio nem é vista por mais ninguém: serve ao
    trabalho do próprio usuário, que baixa a lista em CSV. Fica guardada até
    ele a apagar (ou até a conta ser excluída).
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fichas',
    )
    palavra = models.CharField(max_length=100)
    classe_gramatical = models.CharField(max_length=50, blank=True)
    processo_formacao = models.CharField(max_length=100, blank=True)
    definicao = models.TextField(max_length=2000, blank=True)
    abonacao = models.TextField(max_length=3000, blank=True)
    fonte = models.CharField(max_length=200, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['palavra', '-criada_em']
        verbose_name = 'ficha pessoal'
        verbose_name_plural = 'fichas pessoais'

    def __str__(self):
        return f'{self.palavra} ({self.usuario})'
