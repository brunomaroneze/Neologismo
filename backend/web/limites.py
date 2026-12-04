"""Limite de tentativas para os formulários do site.

A API tem os throttles do DRF; os formulários HTML do site não passam por
eles. Sem isto, curtir e enviar verbetes pelo site não teriam limite. Usa o
mesmo cache do throttle do DRF (tabela no Postgres em produção), então o
limite vale para todos os workers do gunicorn.

Quando a mesma ação existe no site e na API e a cota deve ser uma só (o
extrator), a view da API usa `LimiteDoSite`, que conta no mesmo contador.
"""

import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

# escopo: (tentativas, janela em segundos) — os mesmos valores da API.
# Login, cadastro e senha ficam com os limites do próprio allauth
# (ACCOUNT_RATE_LIMITS); aqui só o que é do site.
LIMITES = {
    'envio': (30, 3600),
    'curtida': (120, 60),
    # Cada análise de texto ocupa um worker por alguns segundos. Cota única
    # para o site e a API (/api/extrator/).
    'extrator': (60, 3600),
    'ficha': (300, 3600),
    'comentario': (20, 3600),
    'imagem_blog': (60, 3600),
}


def _ip(request):
    # Atrás do nginx o IP real chega em X-Real-IP; o backend só escuta em
    # 127.0.0.1, então o header não pode ser forjado por quem vem de fora.
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR', '')


def _chave(request, escopo):
    quem = request.user.pk if request.user.is_authenticated else _ip(request)
    return f'web:limite:{escopo}:{quem}'


def excedeu(request, escopo):
    """Conta uma tentativa e diz se o limite do escopo foi ultrapassado."""
    tentativas, janela = LIMITES[escopo]
    chave = _chave(request, escopo)

    # `add` só cria se não existir: a janela começa na primeira tentativa.
    if cache.add(chave, 1, janela):
        # O início da janela, para a API dizer quanto falta (Retry-After).
        cache.set(f'{chave}:inicio', time.time(), janela)
        return False
    try:
        return cache.incr(chave) > tentativas
    except ValueError:
        # A chave expirou entre o `add` e o `incr`.
        cache.add(chave, 1, janela)
        cache.set(f'{chave}:inicio', time.time(), janela)
        return False


def segundos_para_liberar(request, escopo):
    """Quanto falta para a janela do escopo acabar (None se não se sabe)."""
    _, janela = LIMITES[escopo]
    inicio = cache.get(f'{_chave(request, escopo)}:inicio')
    if inicio is None:
        return None
    return max(0, int(inicio + janela - time.time()) + 1)


class LimiteDoSite(BaseThrottle):
    """Throttle do DRF que conta no mesmo contador dos formulários do site.

    A view define `throttle_scope` com um escopo de LIMITES.
    """

    def allow_request(self, request, view):
        self.request = request
        self.escopo = view.throttle_scope
        return not excedeu(request, self.escopo)

    def wait(self):
        return segundos_para_liberar(self.request, self.escopo)
