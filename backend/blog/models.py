from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .html import resumo


def nome_publico(usuario):
    """Nome do perfil, ou o nome de usuário se a pessoa não preencheu."""
    if usuario is None:
        return 'Equipe Neoscópio'
    return usuario.get_full_name() or usuario.username


def iniciais(nome):
    partes = nome.split()
    if not partes:
        return '?'
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else '')).upper()


class Post(models.Model):
    """Texto do blog. Só a equipe (pesquisadores e administradores) escreve."""

    RASCUNHO = 'rascunho'
    PUBLICADO = 'publicado'
    SITUACOES = [(RASCUNHO, 'Rascunho'), (PUBLICADO, 'Publicado')]

    titulo = models.CharField('título', max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='posts_blog',
    )
    # HTML já limpo por blog.html.limpar; o template o exibe com |safe.
    conteudo = models.TextField('conteúdo')
    resumo = models.TextField(blank=True, editable=False)
    situacao = models.CharField(max_length=10, choices=SITUACOES, default=RASCUNHO, db_index=True)
    publicado_em = models.DateTimeField(null=True, blank=True, db_index=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    visualizacoes = models.PositiveIntegerField(default=0)
    curtidas = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='posts_curtidos',
    )

    class Meta:
        ordering = ['-publicado_em', '-criado_em']

    def __str__(self):
        return self.titulo

    def save(self, *args, **kwargs):
        # O endereço não muda depois de criado: links já compartilhados
        # continuam valendo mesmo que o título seja corrigido.
        if not self.slug:
            self.slug = self._slug_livre()
        if self.publicado and self.publicado_em is None:
            self.publicado_em = timezone.now()
        self.resumo = resumo(self.conteudo)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('blog:post', args=[self.slug])

    @property
    def publicado(self):
        return self.situacao == self.PUBLICADO

    @property
    def nome_autor(self):
        return nome_publico(self.autor)

    @property
    def iniciais_autor(self):
        return iniciais(self.nome_autor)

    def _slug_livre(self):
        base = slugify(self.titulo)[:200] or 'post'
        candidato, n = base, 2
        while Post.objects.filter(slug=candidato).exclude(pk=self.pk).exists():
            candidato, n = f'{base}-{n}', n + 1
        return candidato


class CurtidaAnonima(models.Model):
    """Curtida de quem não tem conta, identificado pelo cookie de visitante.

    Qualquer pessoa curte um post. Quem está logado curte pela conta
    (`Post.curtidas`); quem não está, por aqui. O total exibido soma os dois.
    """

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='curtidas_anonimas')
    visitante = models.CharField(max_length=32, db_index=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['post', 'visitante'], name='blog_curtida_anonima_unica',
            ),
        ]

    def __str__(self):
        return f'Visitante em {self.post}'


class Comentario(models.Model):
    """Comentário de um usuário logado. A equipe e o autor podem apagar."""

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comentarios')
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='comentarios_blog',
    )
    texto = models.TextField(max_length=2000)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Como no grupo do site antigo: o mais recente primeiro.
        ordering = ['-criado_em']

    def __str__(self):
        return f'{self.autor} em {self.post}'

    @property
    def nome_autor(self):
        return nome_publico(self.autor)

    @property
    def iniciais_autor(self):
        return iniciais(self.nome_autor)
