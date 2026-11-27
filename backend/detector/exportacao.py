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
    'neologismo', 'lema', 'classe_gramatical', 'processo_sugerido', 'confianca',
    'ocorrencias', 'no_neoscopio', 'no_volp', 'sentenca',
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
        for frase in c.frases or [c.frase]:
            escritor.writerow([_seguro(v) for v in (
                c.palavra, c.lema, c.classe, c.processo, f'{c.confianca_pct}%',
                c.ocorrencias, link, 'sim' if c.no_volp else 'não',
                _destacar(frase, c.palavra),
            )])
    return saida.getvalue()
