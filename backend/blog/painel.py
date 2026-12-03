"""Blog no painel: lista, edição e imagens. Só pesquisadores e administradores."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from web.limites import excedeu
from web.painel import _contexto, equipe_required

from . import imagens
from .forms import PostForm
from .models import Post
from .permissoes import pode_editar


@equipe_required
@require_GET
def posts(request):
    qs = (
        Post.objects.select_related('autor')
        .annotate(total_comentarios=Count('comentarios'))
        .order_by('-criado_em', '-pk')
    )
    situacao = request.GET.get('situacao', '')
    if situacao in (Post.RASCUNHO, Post.PUBLICADO):
        qs = qs.filter(situacao=situacao)
    pagina = Paginator(qs, 30).get_page(request.GET.get('pagina'))
    for item in pagina.object_list:
        item.editavel = pode_editar(request.user, item)
    return render(request, 'blog/painel/posts.html', _contexto(
        request, 'blog', pagina=pagina, situacao=situacao,
    ))


@equipe_required
def editar(request, pk=None):
    instancia = get_object_or_404(Post, pk=pk) if pk else None
    if instancia and not pode_editar(request.user, instancia):
        return render(request, 'web/sem_permissao.html', status=403)

    form = PostForm(request.POST or None, instance=instancia)
    if request.method == 'POST' and form.is_valid():
        post = form.save(commit=False)
        if instancia is None:
            post.autor = request.user
        publicar = 'publicar' in request.POST
        if publicar:
            post.situacao = Post.PUBLICADO
        elif 'rascunho' in request.POST:
            post.situacao = Post.RASCUNHO
        post.save()

        if post.publicado:
            messages.success(request, f'"{post.titulo}" está publicado no blog.')
            return redirect(post)
        messages.success(request, f'Rascunho "{post.titulo}" salvo. Só a equipe consegue vê-lo.')
        return redirect('blog:painel_editar', pk=post.pk)

    return render(request, 'blog/painel/editar.html', _contexto(
        request, 'blog', form=form, post=instancia,
    ))


@equipe_required
@require_POST
def remover(request, pk):
    post = get_object_or_404(Post, pk=pk)
    if not pode_editar(request.user, post):
        return render(request, 'web/sem_permissao.html', status=403)
    titulo = post.titulo
    post.delete()
    messages.success(request, f'O post "{titulo}" foi apagado.')
    return redirect('blog:painel_posts')


@equipe_required
@require_POST
def imagem(request):
    """Recebe uma imagem do editor e devolve a URL para inserir no texto."""
    if excedeu(request, 'imagem_blog'):
        return JsonResponse({'detail': 'Muitas imagens em pouco tempo. Aguarde.'}, status=429)
    arquivo = request.FILES.get('imagem')
    if arquivo is None:
        return JsonResponse({'detail': 'Nenhuma imagem enviada.'}, status=400)
    try:
        url = imagens.salvar(arquivo)
    except imagens.ImagemPesada:
        return JsonResponse({'detail': imagens.MENSAGEM_PESADA}, status=400)
    except imagens.ImagemGrandeDemais:
        return JsonResponse({'detail': imagens.MENSAGEM_GRANDE}, status=400)
    except imagens.ImagemInvalida:
        return JsonResponse({'detail': imagens.MENSAGEM_FORMATO}, status=400)
    return JsonResponse({'url': url})
