"""Resultado do detector em CSV.

Mesmo formato do neologism_detector: separador `;` (o que o Excel em
português espera), uma linha por frase em que o candidato aparece e a palavra
destacada entre < > na frase. Sai com BOM para o Excel reconhecer o UTF-8 e
não estragar os acentos.
"""

import csv
import io
import re

from django.conf import settings
from django.urls import reverse

COLUNAS = [
    'neologismo', 'lema', 'classe_gramatical', 'ocorrencias', 'no_neoscopio', 'no_volp',
    'corpus_exclusao_ocorrencias', 'corpus_exclusao_desde', 'sentenca',
]
# Célula que começa com um destes vira fórmula no Excel ("injeção de CSV").
INICIO_DE_FORMULA = ('=', '+', '-', '@', '\t', '\r')


def _seguro(valor):
    valor = str(valor)
    return "'" + valor if valor.startswith(INICIO_DE_FORMULA) else valor


def _destacar(frase, palavra):
    padrao = re.compile(r'(?<!\w)(' + re.escape(palavra) + r')(?!\w)', re.IGNORECASE)
    return padrao.sub(r'<\1>', frase)


def gerar_csv(resultado):
    saida = io.StringIO()
    saida.write('﻿')
    escritor = csv.writer(saida, delimiter=';', lineterminator='\r\n')
    escritor.writerow(COLUNAS)
    for c in sorted(resultado.candidatos, key=lambda c: c.palavra):
        link = (
            settings.SITE_URL + reverse('web:verbete', args=[c.registrado.pk])
            if c.registrado else ''
        )
        atestacao = c.atestacao
        for frase in c.frases or [c.frase]:
            escritor.writerow([_seguro(v) for v in (
                c.palavra, c.lema, c.classe, c.ocorrencias, link, 'sim' if c.no_volp else 'não',
                atestacao.ocorrencias if atestacao else 0,
                (atestacao.primeiro_ano or '') if atestacao else '',
                _destacar(frase, c.palavra),
            )])
    return saida.getvalue()


COLUNAS_FICHAS = [
    'palavra', 'classe_gramatical', 'processo_formacao', 'definicao', 'abonacao', 'fonte',
    'guardada_em',
]


def gerar_csv_fichas(fichas):
    """As fichas pessoais de um usuário, no mesmo formato (`;`, UTF-8 com BOM)."""
    saida = io.StringIO()
    saida.write('\ufeff')
    escritor = csv.writer(saida, delimiter=';', lineterminator='\r\n')
    escritor.writerow(COLUNAS_FICHAS)
    for f in fichas:
        escritor.writerow([_seguro(v) for v in (
            f.palavra, f.classe_gramatical, f.processo_formacao, f.definicao, f.abonacao,
            f.fonte, f.criada_em.strftime('%Y-%m-%d'),
        )])
    return saida.getvalue()
