"""Lançamento restrito: o público vê só os verbetes, o blog e as páginas
informativas.

Enquanto o tratamento de dados pessoais (LGPD) não é aprovado pelas
universidades, as funções que pedem conta ou guardam dados de quem visita
ficam só para a equipe (is_staff: pesquisadores, bolsistas e
administradores): cadastro, extrator, envio de neologismos, perfil,
curtidas e comentários do blog. A equipe entra pela página de login, que
continua no ar, mas sem link no menu.

Liga e desliga com SITE_RESTRITO no .env (padrão: ligado). O bloqueio é
feito aqui, no servidor, e não só escondendo os links: vale também para a
API e para quem digita o endereço.
"""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

MENSAGEM = (
    'Esta funcionalidade ainda não está aberta ao público: por enquanto, só a '
    'equipe do projeto tem acesso.'
)

# Abertos a todos, também para envio de formulário: login da equipe, saída,
# recuperação de senha, confirmação de e-mail, login social (o cadastro
# social é barrado pelo adaptador) e o admin do Django, que tem a sua
# própria exigência de equipe.
LIVRES = (
    '/admin/',
    '/api/health/',
    '/api/login/',
    '/api/logout/',
    '/api/senha/',
    '/conta/login/',
    '/conta/logout/',
    '/conta/password/reset/',
    '/conta/confirm-email/',
    '/conta/google/',
    '/conta/facebook/',
)

# Fechados ao público também para leitura.
FECHADOS = (
    '/conta/',
    '/extrator',
    '/enviar',
    '/minhas-palavras',
    '/perfil',
    '/cadastro',
    '/api/cadastro/',
    '/api/extrator/',
    '/api/me/',
    '/api/neologismos/meus/',
)

SEGUROS = ('GET', 'HEAD', 'OPTIONS')


def _usuario(request):
    usuario = getattr(request, 'user', None)
    if usuario is not None and usuario.is_authenticated:
        return usuario
    # Na API, a equipe também entra por token, que o middleware de sessão
    # não enxerga.
    if request.path.startswith('/api/'):
        try:
            autenticado = TokenAuthentication().authenticate(request)
        except AuthenticationFailed:
            return None
        if autenticado:
            return autenticado[0]
    return None


def eh_equipe(request):
    usuario = _usuario(request)
    return bool(usuario and usuario.is_active and usuario.is_staff)


def restrito_para(request):
    """True se o site está em lançamento restrito e quem visita não é da equipe."""
    return settings.SITE_RESTRITO and not eh_equipe(request)


def bloqueado(request):
    caminho = request.path
    if caminho.startswith(LIVRES):
        return False
    if caminho.startswith(FECHADOS):
        return True
    return request.method not in SEGUROS


class LancamentoRestritoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.SITE_RESTRITO and bloqueado(request) and not eh_equipe(request):
            if request.path.startswith('/api/'):
                return JsonResponse({'detail': MENSAGEM}, status=403)
            return render(request, 'web/indisponivel.html', {'mensagem': MENSAGEM}, status=403)
        return self.get_response(request)


def contexto(request):
    """Para os templates esconderem os links do que está fechado."""
    return {
        'site_restrito': restrito_para(request),
        # Igual para todos, inclusive a equipe: os textos legais do site.
        'lancamento_restrito': settings.SITE_RESTRITO,
    }
