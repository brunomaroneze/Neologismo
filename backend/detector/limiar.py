"""Limiar do corpus de exclusão, proporcional ao tamanho do córpus.

Uma palavra com pelo menos MIN_POR_MILHAO ocorrências por milhão de palavras
do corpus de exclusão é filtrada; abaixo disso, continua candidata com a
indicação "atestada N vezes, desde ANO". Com 0,02 por milhão (uma ocorrência
a cada 50 milhões de palavras), o córpus jornalístico antigo (168 milhões)
dava 3 ocorrências, e o atual (Carolina + Veja + Terra até 2021, 1,3 bilhão)
dá 26. O total de palavras vem do corpus-exclusao-fontes.tsv, gravado pelo
gerar_lista_corpus ao lado da lista.
"""

import functools
from pathlib import Path

MIN_POR_MILHAO = 0.02
DADOS = Path(__file__).resolve().parent / 'dados'
ARQUIVO_FONTES = 'corpus-exclusao-fontes.tsv'


def minimo_ocorrencias(total_palavras):
    return max(1, round(total_palavras * MIN_POR_MILHAO / 1_000_000))


@functools.cache
def total_palavras(dados=DADOS):
    with open(Path(dados) / ARQUIVO_FONTES, encoding='utf-8') as arquivo:
        next(arquivo)
        return sum(int(linha.rstrip('\n').split('\t')[2]) for linha in arquivo if linha.strip())


def minimo_do_corpus(dados=DADOS):
    return minimo_ocorrencias(total_palavras(dados))
