"""Extrator de neologismos, aberto a qualquer usuário com conta.

- Texto colado (até 20 mil caracteres): resultado na tela, com os candidatos
  marcados, e download em CSV.
- Arquivo TXT (até 300 mil caracteres): vai para a fila, é processado em
  segundo plano (comando processar_analises) e o usuário recebe um e-mail
  quando o CSV fica pronto.

"Não é neologismo" depende de quem marca: a equipe (pesquisadores e
administradores) tira a palavra das análises de todos; um usuário comum, só
das dele. Os descartes dos usuários comuns não mudam a lista geral; quando
muitos descartam a mesma palavra, ela aparece no painel como sugestão para a
equipe.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from detector.analise import MAX_CARACTERES, MAX_CARACTERES_ARQUIVO, analisar
from detector.exportacao import gerar_csv, gerar_csv_fichas
from detector.fila import DIAS_GUARDADA, MAX_NA_FILA_POR_USUARIO
from detector.models import (
    MIN_OCORRENCIAS_CORPUS,
    AnaliseArquivo,
    FichaPessoal,
    PalavraDescartada,
    PalavraIgnorada,
)

from .forms import FichaForm
from .limites import excedeu

CHAVE_TEXTO = 'detector_texto'
CHAVE_FONTE = 'detector_fonte'
# Bytes de um TXT de 300 mil caracteres com folga para acentos em UTF-8.
MAX_BYTES_ARQUIVO = 2 * 1024 * 1024
CODIFICACOES = ('utf-8-sig', 'cp1252', 'latin-1')


def _resultado_na_sessao(request, com_trechos=True):
    texto = request.session.get(CHAVE_TEXTO, '')
    if not texto:
        return '', None
    return texto, analisar(texto, usuario=request.user, com_trechos=com_trechos)


def _csv(conteudo, nome):
    resposta = HttpResponse(conteudo, content_type='text/csv; charset=utf-8')
    resposta['Content-Disposition'] = f'attachment; filename="{nome}"'
    return resposta


def extrator(request):
    if not request.user.is_authenticated:
        if request.method == 'POST':
            return redirect(f"{reverse('account_login')}?next={reverse('web:extrator')}")
        return render(request, 'web/extrator/analisar.html', {
            'precisa_entrar': True, 'min_ocorrencias': MIN_OCORRENCIAS_CORPUS,
        })

    if request.method == 'POST':
        texto = request.POST.get('texto', '').replace('\x00', '').strip()
        fonte = request.POST.get('fonte', '').strip()[:200]
        if not texto:
            messages.info(request, 'Cole um texto para analisar.')
            return redirect('web:extrator')
        if excedeu(request, 'extrator'):
            messages.error(
                request, 'Você fez muitas análises em pouco tempo. Tente de novo daqui a pouco.',
            )
            return redirect('web:extrator')
        if len(texto) > MAX_CARACTERES:
            messages.info(
                request,
                f'O texto tem {len(texto)} caracteres; foram analisados os primeiros '
                f'{MAX_CARACTERES}. Para textos maiores, envie um arquivo TXT.',
            )
        # Guardado na sessão: ao marcar uma palavra como "não é neologismo" a
        # página é refeita com a mesma análise, sem colar o texto de novo.
        request.session[CHAVE_TEXTO] = texto[:MAX_CARACTERES]
        request.session[CHAVE_FONTE] = fonte
        return redirect(f"{reverse('web:extrator')}?resultado=1")

    texto, resultado = _resultado_na_sessao(request) if request.GET.get('resultado') else ('', None)
    return render(request, 'web/extrator/analisar.html', {
        'texto': texto,
        'fonte': request.session.get(CHAVE_FONTE, '') if texto else '',
        'resultado': resultado,
        'max_caracteres': MAX_CARACTERES,
        'max_caracteres_arquivo': MAX_CARACTERES_ARQUIVO,
        'min_ocorrencias': MIN_OCORRENCIAS_CORPUS,
    })


@login_required
@require_GET
def extrator_csv(request):
    _, resultado = _resultado_na_sessao(request, com_trechos=False)
    if resultado is None:
        messages.info(request, 'Analise um texto antes de baixar a planilha.')
        return redirect('web:extrator')
    return _csv(gerar_csv(resultado), 'neologismos.csv')


@login_required
@require_POST
def extrator_descartar(request):
    palavra = request.POST.get('palavra', '').strip().lower()[:100]
    if palavra:
        if request.user.is_staff:
            PalavraIgnorada.objects.get_or_create(
                palavra=palavra,
                defaults={'marcada_por': request.user, 'origem': PalavraIgnorada.EQUIPE},
            )
            messages.success(
                request, f'"{palavra}" não vai mais aparecer como candidato para ninguém.',
            )
        else:
            PalavraDescartada.objects.get_or_create(usuario=request.user, palavra=palavra)
            messages.success(
                request,
                f'"{palavra}" não vai mais aparecer nas suas análises. '
                'Você pode desfazer isso em "Palavras descartadas".',
            )
    return redirect(f"{reverse('web:extrator')}?resultado=1#candidatos")


def _ler_txt(arquivo):
    """Texto do arquivo, ou (None, mensagem de erro)."""
    if not arquivo.name.lower().endswith('.txt'):
        return None, 'Envie um arquivo de texto simples (.txt).'
    if arquivo.size > MAX_BYTES_ARQUIVO:
        return None, 'O arquivo passa de 2 MB. Divida o texto em partes menores.'
    conteudo = arquivo.read()
    for codificacao in CODIFICACOES:
        try:
            texto = conteudo.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    # O Postgres não guarda o caractere nulo em campos de texto.
    texto = texto.replace('\x00', '').strip()
    if not texto:
        return None, 'O arquivo está vazio.'
    if len(texto) > MAX_CARACTERES_ARQUIVO:
        return None, (
            f'O arquivo tem {len(texto)} caracteres; o limite é {MAX_CARACTERES_ARQUIVO}. '
            'Divida o texto em partes menores.'
        )
    return texto, None


@login_required
@require_POST
def extrator_arquivo(request):
    arquivo = request.FILES.get('arquivo')
    if arquivo is None:
        messages.info(request, 'Escolha um arquivo TXT para enviar.')
        return redirect('web:extrator')

    na_fila = AnaliseArquivo.objects.filter(
        usuario=request.user,
        situacao__in=[AnaliseArquivo.PENDENTE, AnaliseArquivo.PROCESSANDO],
    ).count()
    if na_fila >= MAX_NA_FILA_POR_USUARIO:
        messages.error(
            request,
            f'Você já tem {na_fila} arquivos na fila. Espere algum terminar para enviar outro.',
        )
        return redirect('web:minhas_analises')

    texto, erro = _ler_txt(arquivo)
    if erro:
        messages.error(request, erro)
        return redirect('web:extrator')

    AnaliseArquivo.objects.create(
        usuario=request.user, nome_arquivo=arquivo.name[-200:], texto=texto,
    )
    aviso = (
        f'Você vai receber um e-mail em {request.user.email} quando a análise terminar.'
        if request.user.email else 'A planilha vai aparecer aqui quando a análise terminar.'
    )
    messages.success(request, f'"{arquivo.name}" entrou na fila. {aviso}')
    return redirect('web:minhas_analises')


@login_required
@require_GET
def minhas_analises(request):
    return render(request, 'web/extrator/analises.html', {
        'analises': AnaliseArquivo.objects.filter(usuario=request.user).defer('texto', 'csv'),
        'dias_guardada': DIAS_GUARDADA,
    })


@login_required
@require_GET
def analise_baixar(request, pk):
    analise = get_object_or_404(
        AnaliseArquivo, pk=pk, usuario=request.user, situacao=AnaliseArquivo.CONCLUIDA,
    )
    return _csv(analise.csv, analise.nome_csv)


@login_required
@require_POST
def analise_remover(request, pk):
    analise = get_object_or_404(AnaliseArquivo, pk=pk, usuario=request.user)
    analise.delete()
    messages.success(request, f'A análise de "{analise.nome_arquivo}" foi apagada.')
    return redirect('web:minhas_analises')


@login_required
@require_GET
def descartadas(request):
    return render(request, 'web/extrator/descartadas.html', {
        'palavras': PalavraDescartada.objects.filter(usuario=request.user),
    })


@login_required
@require_POST
def descartada_restaurar(request, pk):
    descarte = get_object_or_404(PalavraDescartada, pk=pk, usuario=request.user)
    descarte.delete()
    messages.success(request, f'"{descarte.palavra}" volta a aparecer nas suas análises.')
    return redirect('web:extrator_descartadas')


# --- Lista pessoal (fichas) ---------------------------------------------------
#
# O usuário comum guarda os candidatos que lhe interessam, com os dados que
# quiser preencher, e baixa a lista em CSV. Nada disso entra no banco do
# Neoscópio nem é visto por outra pessoa.

# Teto de fichas por conta: evita que uma conta use o banco como depósito.
MAX_FICHAS_POR_USUARIO = 5000


@login_required
@require_GET
def fichas(request):
    return render(request, 'web/extrator/fichas.html', {
        'fichas': FichaPessoal.objects.filter(usuario=request.user),
        'max_fichas': MAX_FICHAS_POR_USUARIO,
    })


@login_required
def ficha(request, pk=None):
    """Nova ficha (com os dados do candidato na querystring) ou edição de uma."""
    existente = get_object_or_404(FichaPessoal, pk=pk, usuario=request.user) if pk else None
    iniciais = {} if existente else {
        'palavra': request.GET.get('palavra', '')[:100],
        'classe_gramatical': request.GET.get('classe', '')[:50],
        'abonacao': request.GET.get('frase', '')[:3000],
        'fonte': request.GET.get('fonte', '')[:200],
    }
    form = FichaForm(request.POST or None, instance=existente, initial=iniciais)

    if request.method == 'POST':
        if existente is None:
            total = FichaPessoal.objects.filter(usuario=request.user).count()
            if total >= MAX_FICHAS_POR_USUARIO:
                messages.error(
                    request,
                    f'Sua lista chegou a {MAX_FICHAS_POR_USUARIO} fichas. '
                    'Baixe o CSV e apague as que não usa mais.',
                )
                return redirect('web:fichas')
            if excedeu(request, 'ficha'):
                messages.error(request, 'Muitas fichas em pouco tempo. Tente daqui a pouco.')
                return redirect('web:fichas')
        if form.is_valid():
            nova = form.save(commit=False)
            nova.usuario = request.user
            nova.save()
            messages.success(request, f'"{nova.palavra}" está na sua lista.')
            if existente is None and request.POST.get('voltar_ao_extrator'):
                return redirect(f"{reverse('web:extrator')}?resultado=1#candidatos")
            return redirect('web:fichas')

    return render(request, 'web/extrator/ficha.html', {
        'form': form, 'ficha': existente,
    })


@login_required
@require_POST
def ficha_remover(request, pk):
    existente = get_object_or_404(FichaPessoal, pk=pk, usuario=request.user)
    existente.delete()
    messages.success(request, f'"{existente.palavra}" saiu da sua lista.')
    return redirect('web:fichas')


@login_required
@require_GET
def fichas_csv(request):
    return _csv(
        gerar_csv_fichas(FichaPessoal.objects.filter(usuario=request.user)),
        'minhas_fichas_neoscopio.csv',
    )
