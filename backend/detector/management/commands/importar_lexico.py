"""Carrega no banco as listas de palavras do extrator (detector/dados/):

- PalavraLexico (filtra): a "Lista de todas as palavras do português
  brasileiro" do IME-USP (ime-usp.txt.gz) mais as palavras com pelo menos
  MIN_OCORRENCIAS_CORPUS ocorrências no corpus de exclusão
  (corpus-exclusao.tsv.gz, gerado pelo comando gerar_lista_corpus);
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
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from detector.models import (
    MIN_OCORRENCIAS_CORPUS,
    PalavraAtestada,
    PalavraLexico,
    PalavraVolp,
)

DADOS = Path(__file__).resolve().parents[2] / 'dados'
ARQUIVO_VOLP = 'volp.txt.gz'
LOTE = 5000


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


def ler_corpus():
    """{forma: (ocorrências, primeiro ano)} do corpus de exclusão."""
    corpus = {}
    with gzip.open(DADOS / 'corpus-exclusao.tsv.gz', 'rt', encoding='utf-8') as arquivo:
        next(arquivo)
        for linha in arquivo:
            palavra, ocorrencias, ano = linha.rstrip('\n').split('\t')
            ano = int(ano) if ano else None
            for forma in {palavra, _sem_trema(palavra)}:
                n, primeiro = corpus.get(forma, (0, None))
                anos = [a for a in (primeiro, ano) if a]
                corpus[forma] = (n + int(ocorrencias), min(anos) if anos else None)
    return corpus


def montar_listas():
    corpus = ler_corpus()
    filtro = ler_lista('ime-usp.txt.gz') | {
        p for p, (n, _) in corpus.items() if n >= MIN_OCORRENCIAS_CORPUS
    }
    atestadas = {p: v for p, v in corpus.items() if p not in filtro}
    listas = {
        PalavraLexico: [PalavraLexico(palavra=p) for p in sorted(filtro)],
        PalavraAtestada: [
            PalavraAtestada(palavra=p, ocorrencias=n, primeiro_ano=a)
            for p, (n, a) in sorted(atestadas.items())
        ],
    }
    # Sem o arquivo, o VOLP fica de fora: uma lista vazia apagaria a tabela
    # já carregada no banco.
    if (DADOS / ARQUIVO_VOLP).exists():
        listas[PalavraVolp] = [PalavraVolp(palavra=p) for p in sorted(ler_lista(ARQUIVO_VOLP))]
    return listas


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
        for modelo, objetos in montar_listas().items():
            nome = modelo._meta.verbose_name_plural
            if se_vazio and modelo.objects.count() == len(objetos):
                self.stdout.write(f'{nome}: já carregadas.')
                continue
            with transaction.atomic():
                modelo.objects.all().delete()
                for inicio in range(0, len(objetos), LOTE):
                    modelo.objects.bulk_create(objetos[inicio:inicio + LOTE])
            self.stdout.write(self.style.SUCCESS(f'{nome}: {len(objetos)} carregadas.'))
