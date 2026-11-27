"""Gera detector/dados/corpus-exclusao.tsv.gz a partir do corpus de exclusão.

    python manage.py gerar_lista_corpus /caminho/da/pasta/com/os/zips

O corpus de exclusão de Jesus (2026) é um conjunto de textos jornalísticos de
2007 a 2019, distribuído em arquivos .zip (um por portal: G1_E, IstoE_E,
OD_E, R7_E, Terra_E, UOL_E, Veja_E), cada um com arquivos .txt. Os textos
não ficam no repositório; só a lista de palavras gerada aqui.

Para cada forma (em minúsculas), a lista registra quantas vezes ela ocorre e
o primeiro ano em que aparece. O ano vem do nome do arquivo (ex.:
"Veja_E/news-2016.txt", "UOL_E/2015/11-2015.txt"); arquivos com ano
posterior a ANO_LIMITE são ignorados.

Tokenização: sequências de letras do português, com hífen interno
(ex.: "ex-ministro"). Números, pontuação e o resto ficam de fora.
"""

import collections
import gzip
import re
import zipfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

SAIDA = Path(__file__).resolve().parents[2] / 'dados' / 'corpus-exclusao.tsv.gz'
ANO_LIMITE = 2019
LETRA = 'A-Za-zÁÀÂÃÉÊÍÓÔÕÚÜÇáàâãéêíóôõúüç'
TOKEN = re.compile(rf'[{LETRA}]+(?:-[{LETRA}]+)*')
ANO = re.compile(r'(?<!\d)((?:19|20)\d\d)(?!\d)')


def ler_texto(dados):
    try:
        return dados.decode('utf-8')
    except UnicodeDecodeError:
        return dados.decode('cp1252', errors='replace')


class Command(BaseCommand):
    help = 'Gera a lista de palavras do corpus de exclusão (2007-2019).'

    def add_arguments(self, parser):
        parser.add_argument('pasta', help='Pasta com os arquivos .zip do corpus.')
        parser.add_argument('--saida', default=str(SAIDA))

    def handle(self, *args, pasta, saida, **options):
        zips = sorted(Path(pasta).glob('*.zip'))
        if not zips:
            raise CommandError(f'Nenhum .zip em {pasta}.')

        ocorrencias = collections.Counter()
        primeiro_ano = {}
        palavras = arquivos = ignorados = 0

        for caminho in zips:
            with zipfile.ZipFile(caminho) as z:
                for info in z.infolist():
                    if info.is_dir() or not info.filename.lower().endswith('.txt'):
                        continue
                    achado = ANO.search(info.filename)
                    ano = int(achado.group(1)) if achado else None
                    if ano is not None and ano > ANO_LIMITE:
                        ignorados += 1
                        continue
                    arquivos += 1
                    for token in TOKEN.findall(ler_texto(z.read(info))):
                        forma = token.lower()
                        if len(forma) > 100:
                            continue
                        ocorrencias[forma] += 1
                        palavras += 1
                        if ano is not None and ano < primeiro_ano.get(forma, 9999):
                            primeiro_ano[forma] = ano
            self.stdout.write(f'{caminho.name}: {palavras} palavras até aqui')

        with gzip.open(saida, 'wt', encoding='utf-8', compresslevel=9, newline='\n') as f:
            f.write('palavra\tocorrencias\tprimeiro_ano\n')
            for forma in sorted(ocorrencias):
                f.write(f'{forma}\t{ocorrencias[forma]}\t{primeiro_ano.get(forma, "")}\n')

        self.stdout.write(self.style.SUCCESS(
            f'{arquivos} arquivos ({ignorados} ignorados por data), {palavras} palavras, '
            f'{len(ocorrencias)} formas distintas -> {saida}'
        ))
