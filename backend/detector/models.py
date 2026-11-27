from django.conf import settings
from django.db import models


class PalavraLexico(models.Model):
    """Palavra já dicionarizada: o que está aqui não é candidato a neologismo.

    Carregada de detector/dados/lexico.txt.gz pelo comando importar_lexico.
    """

    palavra = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = 'palavra do léxico'
        verbose_name_plural = 'palavras do léxico'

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
    LEGADO = 'legado'
    ORIGENS = [
        (EQUIPE, 'Marcada pela equipe'),
        (SUGESTAO, 'Sugestão dos usuários confirmada'),
        (LEGADO, 'Versão anterior do detector'),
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
