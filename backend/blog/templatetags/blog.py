from django import template
from django.utils import timezone
from django.utils.safestring import mark_safe

from blog.html import limpar
from web.templatetags.verbetes import data_curta

register = template.Library()


@register.filter
def data_relativa(valor):
    """'há 6 horas', 'ontem', 'anteontem', como no grupo do site antigo."""
    if not valor:
        return ''
    agora = timezone.now()
    segundos = (agora - valor).total_seconds()
    if segundos < 60:
        return 'agora há pouco'
    if segundos < 3600:
        minutos = int(segundos // 60)
        return f'há {minutos} minuto{"s" if minutos > 1 else ""}'
    dias = (timezone.localdate(agora) - timezone.localdate(valor)).days
    if dias == 0:
        horas = int(segundos // 3600)
        return f'há {horas} hora{"s" if horas > 1 else ""}'
    if dias == 1:
        return 'ontem'
    if dias == 2:
        return 'anteontem'
    if dias < 7:
        return f'há {dias} dias'
    return data_curta(valor)


@register.filter
def html_limpo(valor):
    """HTML do post passado pelo sanitizador do servidor, pronto para o editor.

    O editor recebe o conteúdo já renderizado no servidor, para o navegador
    nunca converter texto do formulário em HTML (CodeQL js/xss-through-dom).
    """
    return mark_safe(limpar(valor or ''))
