"""Carrega no banco as listas de palavras do extrator (detector/dados/):

- PalavraLexico (filtra): a "Lista de todas as palavras do português
  brasileiro" do IME-USP (ime-usp.txt.gz) mais as palavras do corpus de
  exclusão (corpus-exclusao.tsv.gz, gerado pelo comando gerar_lista_corpus)
  que alcançam o limiar proporcional ao tamanho do córpus (detector/limiar.py:
  0,02 ocorrência por milhão de palavras);
- PalavraAtestada (informa): as palavras do corpus de exclusão com menos
  ocorrências que isso, com a contagem e o primeiro ano;
- PalavraVolp (informa): o VOLP da ABL (volp.txt.gz). Este arquivo não fica
  no repositório (os dados são da ABL): sem ele, a tabela do VOLP é deixada
  como está, e os candidatos só não recebem a indicação "consta no VOLP".

    python manage.py importar_lexico            # recarrega tudo
    python manage.py importar_lexico --se-vazio # só recarrega o que mudou

O entrypoint do container roda a versão --se-vazio a cada start: uma tabela
só é recarregada quando o número de palavras não bate com o dos arquivos
(primeiro deploy ou listas novas); nos demais starts, nada acontece.
"""

import gzip
import itertools
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from detector.limiar import MIN_POR_MILHAO, minimo_do_corpus
from detector.models import (
    PalavraAtestada,
    PalavraLexico,
    PalavraVolp,
)

DADOS = Path(__file__).resolve().parents[2] / 'dados'
ARQUIVO_VOLP = 'volp.txt.gz'
LOTE = 5000  # a lista tem milhões de formas: carga em lotes, sem tudo em memória


def _sem_trema(palavra):
    # O detector procura sempre sem trema ("linguista"); as listas são
    # anteriores ao Acordo Ortográfico e ainda têm "lingüista".
    return palavra.replace('ü', 'u')


def ler_lista(*nomes):
    palavras = set()
    for nome in nomes:
        with gzip.open(DADOS / nome, 'rt', encoding='utf-8') as arquivo:
            palavras |= {linha.strip().lower() for linha in arquivo if linha.strip()}
    palavras |= {_sem_trema(p) for p in palavras}
    return {p for p in palavras if len(p) <= 100}


def _linhas_corpus():
    with gzip.open(DADOS / 'corpus-exclusao.tsv.gz', 'rt', encoding='utf-8') as arquivo:
        next(arquivo)
        for linha in arquivo:
            palavra, ocorrencias, ano = linha.rstrip('\n').split('\t')
            if len(palavra) <= 100:
                yield palavra, int(ocorrencias), int(ano) if ano else None


def ler_corpus():
    """Gera (forma, ocorrências, primeiro ano) do corpus de exclusão.

    Lê o arquivo em fluxo: a lista tem milhões de formas. Só as formas com
    trema e as suas versões sem trema ("lingüiça" e "linguiça") ficam em
    memória, para somar as contagens.
    """
    com_trema = {_sem_trema(p) for p, _n, _a in _linhas_corpus() if 'ü' in p}
    somadas = {}
    for palavra, ocorrencias, ano in _linhas_corpus():
        if 'ü' not in palavra and palavra not in com_trema:
            yield palavra, ocorrencias, ano
            continue
        for forma in {palavra, _sem_trema(palavra)}:
            n, primeiro = somadas.get(forma, (0, None))
            anos = [a for a in (primeiro, ano) if a]
            somadas[forma] = (n + ocorrencias, min(anos) if anos else None)
    for forma, (n, ano) in somadas.items():
        yield forma, n, ano


def montar_listas():
    """Devolve ({modelo: função que gera os campos de cada linha}, contar).

    As linhas são geradas sob demanda, para carregar em lotes sem criar
    milhões de objetos de uma vez; contar() dá o número de linhas de cada
    tabela numa só leitura do corpus (usado pelo --se-vazio a cada start).
    """
    minimo = minimo_do_corpus(DADOS)
    ime = ler_lista('ime-usp.txt.gz')

    def lexico():
        for p in ime:
            yield {'palavra': p}
        for p, n, _ano in ler_corpus():
            if n >= minimo and p not in ime:
                yield {'palavra': p}

    def atestadas():
        for p, n, ano in ler_corpus():
            if n < minimo and p not in ime:
                yield {'palavra': p, 'ocorrencias': n, 'primeiro_ano': ano}

    listas = {PalavraLexico: lexico, PalavraAtestada: atestadas}
    # Sem o arquivo, o VOLP fica de fora: uma lista vazia apagaria a tabela
    # já carregada no banco.
    if (DADOS / ARQUIVO_VOLP).exists():
        volp = ler_lista(ARQUIVO_VOLP)
        listas[PalavraVolp] = lambda: ({'palavra': p} for p in volp)

    def contar():
        contagens = {PalavraLexico: len(ime), PalavraAtestada: 0}
        for p, n, _ano in ler_corpus():
            if p not in ime:
                contagens[PalavraLexico if n >= minimo else PalavraAtestada] += 1
        if PalavraVolp in listas:
            contagens[PalavraVolp] = len(volp)
        return contagens

    return listas, contar


class Command(BaseCommand):
    help = 'Carrega as listas de palavras do extrator de neologismos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--se-vazio', action='store_true',
            help='Só recarrega as tabelas cujo número de palavras não bate com os arquivos.',
        )

    def handle(self, *args, se_vazio=False, **options):
        if not (DADOS / ARQUIVO_VOLP).exists():
            self.stdout.write(self.style.WARNING(
                f'{ARQUIVO_VOLP} não encontrado em {DADOS}: palavras do VOLP mantidas como estão '
                f'({PalavraVolp.objects.count()} no banco).'
            ))
        self.stdout.write(
            f'Limiar do corpus de exclusão: {minimo_do_corpus(DADOS)} ocorrências '
            f'({MIN_POR_MILHAO} por milhão de palavras).'
        )
        listas, contar = montar_listas()
        contagens = contar() if se_vazio else {}
        for modelo, linhas in listas.items():
            nome = modelo._meta.verbose_name_plural
            if se_vazio and modelo.objects.count() == contagens[modelo]:
                self.stdout.write(f'{nome}: já carregadas.')
                continue
            total = 0
            with transaction.atomic():
                modelo.objects.all().delete()
                lotes = (modelo(**campos) for campos in linhas())
                while lote := list(itertools.islice(lotes, LOTE)):
                    modelo.objects.bulk_create(lote)
                    total += len(lote)
            self.stdout.write(self.style.SUCCESS(f'{nome}: {total} carregadas.'))
