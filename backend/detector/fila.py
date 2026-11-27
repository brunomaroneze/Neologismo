"""Fila das análises de arquivo TXT, processada pelo comando processar_analises.

Uma análise por vez, num processo à parte do site: um arquivo de 300 mil
caracteres leva alguns segundos de CPU, e fazer isso dentro da requisição
prenderia um worker do gunicorn (e estouraria o timeout dele). Na fila, o
pico de uso fica limitado a um núcleo, por mais arquivos que cheguem juntos.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from config.emails import avisar_analise_concluida

from .analise import MAX_CARACTERES_ARQUIVO, analisar
from .exportacao import gerar_csv
from .models import AnaliseArquivo

logger = logging.getLogger(__name__)

# Quantos arquivos um usuário pode ter na fila ao mesmo tempo.
MAX_NA_FILA_POR_USUARIO = 3
# Por quantos dias o CSV fica disponível para download.
DIAS_GUARDADA = 30
# Uma análise que derrubou o processo (falta de memória, por exemplo) volta
# para a fila; depois de tantas tentativas, desiste.
MAX_TENTATIVAS = 3


def reabrir_interrompidas():
    """Devolve à fila o que estava em processamento quando o processo caiu."""
    return AnaliseArquivo.objects.filter(situacao=AnaliseArquivo.PROCESSANDO).update(
        situacao=AnaliseArquivo.PENDENTE,
    )


def apagar_vencidas():
    limite = timezone.now() - timedelta(days=DIAS_GUARDADA)
    apagadas, _ = AnaliseArquivo.objects.filter(criada_em__lt=limite).delete()
    return apagadas


def pegar_proxima():
    """Tira a próxima análise da fila e a marca como em processamento."""
    with transaction.atomic():
        analise = (
            AnaliseArquivo.objects.select_for_update(skip_locked=True)
            .filter(situacao=AnaliseArquivo.PENDENTE)
            .order_by('criada_em')
            .first()
        )
        if analise is None:
            return None
        analise.situacao = AnaliseArquivo.PROCESSANDO
        analise.tentativas += 1
        analise.save(update_fields=['situacao', 'tentativas'])
    return analise


def processar(analise):
    if analise.tentativas > MAX_TENTATIVAS:
        _encerrar(analise, AnaliseArquivo.ERRO, erro='O arquivo não pôde ser processado.')
        avisar_analise_concluida(analise)
        return analise

    try:
        resultado = analisar(
            analise.texto, usuario=analise.usuario,
            limite=MAX_CARACTERES_ARQUIVO, com_trechos=False,
        )
    except Exception:
        logger.exception(
            'Falha ao analisar o arquivo %s (análise %s)', analise.nome_arquivo, analise.pk,
        )
        _encerrar(analise, AnaliseArquivo.ERRO, erro='Erro inesperado ao analisar o texto.')
    else:
        analise.csv = gerar_csv(resultado)
        analise.total_palavras = resultado.total_palavras
        analise.total_candidatos = len(resultado.candidatos)
        _encerrar(analise, AnaliseArquivo.CONCLUIDA)
    avisar_analise_concluida(analise)
    return analise


def _encerrar(analise, situacao, erro=''):
    # O texto do usuário só é guardado enquanto espera na fila.
    analise.texto = ''
    analise.situacao = situacao
    analise.erro = erro
    analise.concluida_em = timezone.now()
    analise.save()


def processar_fila():
    """Processa tudo o que está na fila; devolve quantas análises fez."""
    feitas = 0
    while (analise := pegar_proxima()) is not None:
        processar(analise)
        feitas += 1
    return feitas
