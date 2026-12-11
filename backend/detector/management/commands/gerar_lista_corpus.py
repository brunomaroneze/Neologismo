"""Gera detector/dados/corpus-exclusao.tsv.gz a partir do córpus limpo.

    python manage.py gerar_lista_corpus [--origem PASTA] [--ate ANO] [--saida ARQUIVO]

O córpus de exclusão é a parte do córpus local com textos até --ate
(padrão: 2019). O córpus local reúne os textos jornalísticos de Jesus (2026)
e a coleta posterior; antes de gerar a lista, rode limpar_corpus, que junta
os textos num arquivo por site e ano e remove as frases repetidas (entre
elas as barras laterais com textos recentes que contaminavam a coleta).

Para cada forma (em minúsculas), a lista registra quantas vezes ela ocorre e
o primeiro ano em que aparece.

Tokenização: sequências de letras do português, com hífen interno
(ex.: "ex-ministro"). Números, pontuação e o resto ficam de fora.
"""

import collections
import gzip
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.corpus import ANO_CORTE, LIMPO, TOKEN, arquivos, linhas

SAIDA = Path(__file__).resolve().parents[2] / 'dados' / 'corpus-exclusao.tsv.gz'


class Command(BaseCommand):
    help = 'Gera a lista de palavras do córpus de exclusão a partir do córpus limpo.'

    def add_arguments(self, parser):
        parser.add_argument('--origem', default=str(LIMPO), help='Pasta do córpus limpo.')
        parser.add_argument('--ate', type=int, default=ANO_CORTE, help='Último ano incluído.')
        parser.add_argument('--saida', default=str(SAIDA))

    def handle(self, *args, origem, ate, saida, **options):
        if not Path(origem).is_dir():
            raise CommandError(f'{origem} não existe. Rode antes o limpar_corpus.')
        lista = arquivos(origem, ate=ate)
        if not lista:
            raise CommandError(f'Nenhum arquivo até {ate} em {origem}.')

        ocorrencias = collections.Counter()
        primeiro_ano = {}
        palavras = 0
        # Em ordem de ano, o primeiro ano de cada forma é o da primeira vez que aparece.
        for site, ano, caminho in sorted(lista, key=lambda item: item[1]):
            for linha in linhas(caminho):
                for token in TOKEN.findall(linha):
                    forma = token.lower()
                    if len(forma) > 100:
                        continue
                    ocorrencias[forma] += 1
                    palavras += 1
                    primeiro_ano.setdefault(forma, ano)
            self.stdout.write(f'{site} {ano}: {palavras} palavras até aqui')

        with gzip.open(saida, 'wt', encoding='utf-8', compresslevel=9, newline='\n') as f:
            f.write('palavra\tocorrencias\tprimeiro_ano\n')
            for forma in sorted(ocorrencias):
                f.write(f'{forma}\t{ocorrencias[forma]}\t{primeiro_ano[forma]}\n')

        self.stdout.write(self.style.SUCCESS(
            f'{len(lista)} arquivos até {ate}, {palavras} palavras, '
            f'{len(ocorrencias)} formas distintas -> {saida}'
        ))
