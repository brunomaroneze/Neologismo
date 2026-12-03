"""Limpeza do HTML que sai do editor do blog.

O editor do painel produz HTML no navegador, e nada que vem do navegador é
confiável, nem de alguém da equipe (a conta pode ser invadida). O conteúdo
passa por uma lista de permissões antes de ser gravado: só a formatação que o
editor oferece sobrevive. Scripts, estilos, iframes, atributos `on*` e
`javascript:` são descartados.
"""

import re
from html import unescape

import nh3
from django.conf import settings
from django.utils.text import Truncator

TAGS = {
    'p', 'br', 'strong', 'b', 'em', 'i', 'u', 's',
    'h2', 'h3', 'ul', 'ol', 'li', 'blockquote', 'hr',
    'a', 'img', 'figure', 'figcaption',
}
ATRIBUTOS = {
    'a': {'href', 'title'},
    'img': {'src', 'alt', 'width', 'height'},
}

# Fim de bloco vira espaço antes de tirar as tags, senão "</p><p>" cola a
# última palavra de um parágrafo na primeira do seguinte.
_FIM_DE_BLOCO = re.compile(r'<(?:/p|br\s*/?|/h[23]|/li|/blockquote|/figcaption)>', re.I)
_TAG = re.compile(r'<[^>]+>')

TAMANHO_RESUMO = 60  # palavras


def _filtrar_atributo(tag, atributo, valor):
    # Imagem só do próprio site, enviada pelo editor: evita que o post vire
    # vitrine de imagens de terceiros (que podem mudar ou rastrear o leitor).
    if tag == 'img' and atributo == 'src':
        return valor if valor.startswith(f'{settings.MEDIA_URL}blog/') else None
    return valor


def limpar(html):
    """HTML seguro para gravar e exibir com `|safe`."""
    return nh3.clean(
        html or '',
        tags=TAGS,
        attributes=ATRIBUTOS,
        attribute_filter=_filtrar_atributo,
        url_schemes={'http', 'https', 'mailto'},
        link_rel='noopener noreferrer nofollow',
        strip_comments=True,
    ).strip()


def texto(html):
    """Só o texto do post, com os espaços normalizados."""
    # Tag inline (<strong>, <a>) some sem deixar espaço: "<em>x</em>," fica
    # "x,", e não "x ,".
    sem_tags = _TAG.sub('', _FIM_DE_BLOCO.sub(' ', html or ''))
    return ' '.join(unescape(sem_tags).split())


def resumo(html):
    """Começo do texto para o feed, cortado em palavra inteira."""
    return Truncator(texto(html)).words(TAMANHO_RESUMO, truncate='…')


def tem_imagem(html):
    return '<img' in (html or '')
