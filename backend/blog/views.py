"""Páginas públicas do blog: feed, post, curtir e comentar."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from web import visitante
from web.limites import excedeu
from web.views import _destino_seguro

from .forms import ComentarioForm
from .models import Comentario, CurtidaAnonima, Post, iniciais, nome_publico
from .permissoes import pode_apagar_comentario, pode_editar

POR_PAGINA = 10
# Quantos posts a mesma sessão já contou como visualização. Guardar todos
# faria a sessão crescer sem limite.
MAX_VISTOS_NA_SESSAO = 200


def _com_contagens(qs):
    # Com annotate (GROUP BY) o Django ignora o Meta.ordering: a ordem
    # precisa ser explícita, senão a paginação repete ou pula posts.
    return qs.select_related('autor').annotate(
        total_curtidas=(
            Count('curtidas', distinct=True) + Count('curtidas_anonimas', distinct=True)
        ),
        total_comentarios=Count('comentarios', distinct=True),
    ).order_by('-publicado_em', '-criado_em', '-pk')


def _autores():
    """Quem já publicou, para a lateral (no Wix era a lista de membros)."""
    publicados = Q(posts_blog__situacao=Post.PUBLICADO)
    pessoas = list(
        get_user_model().objects
        .annotate(total_posts=Count('posts_blog', filter=publicados))
        .filter(total_posts__gt=0)
        .order_by('-total_posts', 'first_name', 'username')
    )
    for pessoa in pessoas:
        pessoa.nome = nome_publico(pessoa)
        pessoa.iniciais = iniciais(pessoa.nome)
    return pessoas


@require_GET
def lista(request):
    posts = _com_contagens(Post.objects.filter(situacao=Post.PUBLICADO))
    pagina = Paginator(posts, POR_PAGINA).get_page(request.GET.get('pagina'))
    curtidos = _ids_curtidos(request, [p.pk for p in pagina.object_list])
    for item in pagina.object_list:
        item.curtido = item.pk in curtidos
    return render(request, 'blog/lista.html', {
        'pagina': pagina,
        'autores': _autores(),
    })


def _contar_visualizacao(request, post):
    """Uma visualização por sessão: recarregar a página não infla o número."""
    vistos = request.session.get('blog_vistos', [])
    if post.pk in vistos:
        return
    Post.objects.filter(pk=post.pk).update(visualizacoes=F('visualizacoes') + 1)
    post.visualizacoes += 1
    request.session['blog_vistos'] = (vistos + [post.pk])[-MAX_VISTOS_NA_SESSAO:]


def _post_visivel(request, slug):
    post = get_object_or_404(_com_contagens(Post.objects.all()), slug=slug)
    # Rascunho só para quem pode editar: é a pré-visualização do autor.
    if not post.publicado and not pode_editar(request.user, post):
        raise Http404
    return post


@require_GET
def post(request, slug):
    item = _post_visivel(request, slug)
    item.curtido = bool(_ids_curtidos(request, [item.pk]))
    if item.publicado:
        _contar_visualizacao(request, item)
    comentarios = item.comentarios.select_related('autor')
    for comentario in comentarios:
        comentario.pode_apagar = pode_apagar_comentario(request.user, comentario)
    return render(request, 'blog/post.html', {
        'post': item,
        'comentarios': comentarios,
        'form': ComentarioForm(),
        'pode_editar': pode_editar(request.user, item),
        'autores': _autores(),
    })


def _ids_curtidos(request, ids):
    """Quais destes posts quem está vendo já curtiu (pela conta ou pelo cookie)."""
    if request.user.is_authenticated:
        qs = Post.curtidas.through.objects.filter(post_id__in=ids, usuario_id=request.user.pk)
    else:
        quem = visitante.obter(request)
        if not quem:
            return set()
        qs = CurtidaAnonima.objects.filter(post_id__in=ids, visitante=quem)
    return set(qs.values_list('post_id', flat=True))


def _total_curtidas(post):
    return post.curtidas.count() + post.curtidas_anonimas.count()


@require_POST
def curtir(request, slug):
    """Qualquer pessoa curte: pela conta, ou pelo cookie de visitante."""
    item = get_object_or_404(Post, slug=slug, situacao=Post.PUBLICADO)
    quer_json = 'application/json' in request.headers.get('Accept', '')

    if excedeu(request, 'curtida'):
        if quer_json:
            return JsonResponse(
                {'detail': 'Muitas curtidas seguidas. Aguarde um minuto.'}, status=429,
            )
        messages.error(request, 'Muitas curtidas seguidas. Aguarde um minuto.')
        return redirect(item)

    with transaction.atomic():
        # Bloqueia a linha para dois cliques rápidos não se atropelarem.
        item = Post.objects.select_for_update().get(pk=item.pk)
        if request.user.is_authenticated:
            curtido = not item.curtidas.filter(pk=request.user.pk).exists()
            if curtido:
                item.curtidas.add(request.user)
            else:
                item.curtidas.remove(request.user)
        else:
            quem = visitante.garantir(request)
            apagadas, _ = item.curtidas_anonimas.filter(visitante=quem).delete()
            curtido = not apagadas
            if curtido:
                CurtidaAnonima.objects.create(post=item, visitante=quem)

    if quer_json:
        resposta = JsonResponse({'curtido': curtido, 'total': _total_curtidas(item)})
    else:
        resposta = redirect(_destino_seguro(request, request.POST.get('next'), 'blog:lista'))
    return visitante.gravar(request, resposta)


@login_required
@require_POST
def comentar(request, slug):
    item = get_object_or_404(Post, slug=slug, situacao=Post.PUBLICADO)
    destino = f'{item.get_absolute_url()}#comentarios'
    if excedeu(request, 'comentario'):
        messages.error(request, 'Muitos comentários em pouco tempo. Tente daqui a pouco.')
        return redirect(destino)

    form = ComentarioForm(request.POST)
    if form.is_valid():
        novo = form.save(commit=False)
        novo.post, novo.autor = item, request.user
        novo.save()
        messages.success(request, 'Seu comentário foi publicado.')
    else:
        messages.error(request, ' '.join(form.errors.get('texto', ['Comentário inválido.'])))
    return redirect(destino)


@login_required
@require_POST
def comentario_remover(request, pk):
    comentario = get_object_or_404(Comentario.objects.select_related('post'), pk=pk)
    if not pode_apagar_comentario(request.user, comentario):
        return render(request, 'web/sem_permissao.html', status=403)
    comentario.delete()
    messages.success(request, 'Comentário apagado.')
    return redirect(f'{comentario.post.get_absolute_url()}#comentarios')
