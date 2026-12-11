"""Gera detector/dados/corpus-exclusao.tsv.gz a partir dos pacotes derivados.

    python manage.py gerar_lista_corpus [--ate 2021] [--fontes VEJA TERRA ...]
                                        [--origem DERIVADOS] [--saida ARQUIVO]

Soma as contagens de palavras (palavras.tsv.gz) dos pacotes das fontes
escolhidas, com ano até --ate. Os pacotes vêm do derivar_corpus (textos
coletados) e do importar_carolina (Corpus Carolina); ver
detector/derivados.py.

Para cada forma (em minúsculas), a lista registra quantas vezes ela ocorre e
o primeiro ano em que aparece. Grava também, ao lado da lista, um
<nome>-fontes.tsv com as palavras de cada fonte e ano, para a metodologia.
"""

import collections
import gzip
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.derivados import DERIVADOS, ler_palavras, pacotes

SAIDA = Path(__file__).resolve().parents[2] / 'dados' / 'corpus-exclusao.tsv.gz'
ANO_CORTE_EXCLUSAO = 2021


class Command(BaseCommand):
    help = 'Gera a lista de palavras do córpus de exclusão a partir dos pacotes derivados.'

    def add_arguments(self, parser):
        parser.add_argument('--origem', default=str(DERIVADOS), help='Pasta dos pacotes.')
        parser.add_argument('--ate', type=int, default=ANO_CORTE_EXCLUSAO,
                            help='Último ano incluído.')
        parser.add_argument('--fontes', nargs='*', default=None, help='Padrão: todas.')
        parser.add_argument('--saida', default=str(SAIDA))

    def handle(self, *args, origem, ate, fontes, saida, **options):
        if not Path(origem).is_dir():
            raise CommandError(f'{origem} não existe: gere antes os pacotes.')
        lista = pacotes(origem, fontes=fontes, ate=ate)
        if not lista:
            raise CommandError(f'Nenhum pacote até {ate} em {origem}.')

        ocorrencias = collections.Counter()
        primeiro_ano = {}
        por_pacote = []
        for fonte, ano, pasta in lista:
            palavras = 0
            for forma, n in ler_palavras(pasta):
                ocorrencias[forma] += n
                palavras += n
                if ano < primeiro_ano.get(forma, 9999):
                    primeiro_ano[forma] = ano
            por_pacote.append((fonte, ano, palavras))
        total = sum(p for _f, _a, p in por_pacote)

        with gzip.open(saida, 'wt', encoding='utf-8', compresslevel=9, newline='\n') as f:
            f.write('palavra\tocorrencias\tprimeiro_ano\n')
            for forma in sorted(ocorrencias):
                f.write(f'{forma}\t{ocorrencias[forma]}\t{primeiro_ano[forma]}\n')
        fontes_tsv = Path(saida).with_name(Path(saida).name.replace('.tsv.gz', '') + '-fontes.tsv')
        with open(fontes_tsv, 'w', encoding='utf-8', newline='\n') as f:
            f.write('fonte\tano\tpalavras\n')
            for linha in por_pacote:
                f.write('\t'.join(map(str, linha)) + '\n')

        self.stdout.write(self.style.SUCCESS(
            f'{len(lista)} pacotes até {ate}, {total} palavras, '
            f'{len(ocorrencias)} formas distintas -> {saida}'
        ))
