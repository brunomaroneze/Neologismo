"""Limpa os textos do córpus local (EXC e NEO) e grava uma versão por site e ano.

    python manage.py limpar_corpus [--origem PASTA] [--destino PASTA]

A origem é a pasta "Portugues", com as subpastas EXC (2007-2019) e NEO
(2020 em diante), cada uma com uma pasta por site (G1_E, ISTOE_N...). Os
arquivos de origem não são alterados.

A saída junta EXC e NEO de cada site em DESTINO/<SITE>/<ano>.txt (UTF-8, um
parágrafo por linha) e grava DESTINO/relatorio.tsv com as palavras antes e
depois da limpeza. Com o ano em cada arquivo, a fronteira entre córpus de
exclusão e córpus de estudo deixa de depender de mover pastas: quem lê a
saída escolhe o ano de corte.

O que a limpeza faz:
- corrige acentos corrompidos por dupla codificação ("Ã©" -> "é");
- troca espaços especiais por espaço comum e tira hífens invisíveis;
- junta linhas quebradas no meio da frase (linha seguinte recuada);
- remove frases repetidas dentro do mesmo site, mantendo a ocorrência mais
  antiga. A comparação é por frase, e não por linha, porque alguns sites têm
  matérias inteiras numa linha só, ou a mesma matéria repetida junto com o
  título e a legenda. Frases com menos de MINIMO_PALAVRAS palavras ficam
  sempre, para não apagar respostas curtas legítimas.

O ano de cada arquivo é o último ano (20xx) que aparece no caminho: em
"news-DEZEMBRO-2023/1900-27_12_2023.txt" o 1900 é um número de ordem.
"""

import collections
import hashlib
import itertools
import re
import unicodedata
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

CORPUS = Path(__file__).resolve().parents[3] / 'neologismo' / 'data' / 'corpus'
ORIGEM = CORPUS / 'Portugues'
DESTINO = CORPUS / 'limpo'
MINIMO_PALAVRAS = 3

ANO = re.compile(r'(?<!\d)(20\d\d)(?!\d)')
MOJIBAKE = re.compile('[ÃÂ][\u0080-¿]')
ESPACOS = re.compile(r'[\s  -   　]+')
INVISIVEIS = re.compile('[­​-‍⁠﻿]')
FIM_DE_FRASE = re.compile(r'(?<=[.!?…])\s+')
NAO_PALAVRA = re.compile(r'\W+')
TERMINA_FRASE = tuple('.!?…:;"”»)')


def ano_do_caminho(caminho):
    """Último ano 20xx do caminho, ou None."""
    anos = ANO.findall(str(caminho))
    return int(anos[-1]) if anos else None


def nome_do_site(pasta):
    """G1_E, G1_N -> G1; IstoE_E, ISTOE_N -> ISTOE."""
    return re.sub(r'_[EN]$', '', pasta, flags=re.IGNORECASE).upper()


def normalizar(linha):
    if MOJIBAKE.search(linha):
        try:
            linha = linha.encode('cp1252').decode('utf-8')
        except UnicodeError:
            # Não era mojibake (a linha mistura acentos certos e errados):
            # fica como está.
            pass
    linha = unicodedata.normalize('NFC', linha)
    linha = INVISIVEIS.sub('', linha)
    return ESPACOS.sub(' ', linha).strip()


def paragrafos(linhas):
    """Junta linhas brutas em parágrafos.

    Uma linha recuada continua a anterior quando esta não termina em fim de
    frase (texto quebrado em colunas, como no G1 de 2010).
    """
    atual = ''
    for bruta in linhas:
        texto = normalizar(bruta)
        if not texto:
            if atual:
                yield atual
            atual = ''
            continue
        continua = bruta[:1] in (' ', '\t') and atual and not atual.endswith(TERMINA_FRASE)
        if continua:
            atual = f'{atual} {texto}'
        else:
            if atual:
                yield atual
            atual = texto
    if atual:
        yield atual


class Deduplicador:
    """Lembra as frases já vistas (8 bytes por frase) e descarta as repetidas."""

    def __init__(self):
        self.vistas = set()
        self.repetidas = 0

    def filtrar(self, paragrafo):
        mantidas = []
        for frase in FIM_DE_FRASE.split(paragrafo):
            chave = NAO_PALAVRA.sub(' ', frase.casefold()).strip()
            if len(chave.split()) >= MINIMO_PALAVRAS:
                digest = hashlib.blake2b(chave.encode('utf-8'), digest_size=8).digest()
                if digest in self.vistas:
                    self.repetidas += 1
                    continue
                self.vistas.add(digest)
            mantidas.append(frase)
        return ' '.join(mantidas)


def arquivos_por_site(origem):
    """{site: [(ano, caminho), ...]} em ordem cronológica, mais os sem ano."""
    sites = collections.defaultdict(list)
    sem_ano = []
    for corpus in ('EXC', 'NEO'):
        pasta = origem / corpus
        if not pasta.is_dir():
            continue
        for pasta_site in sorted(p for p in pasta.iterdir() if p.is_dir()):
            site = nome_do_site(pasta_site.name)
            for caminho in pasta_site.rglob('*'):
                if not caminho.is_file():
                    continue
                ano = ano_do_caminho(caminho.relative_to(origem))
                if ano is None:
                    sem_ano.append(caminho)
                else:
                    sites[site].append((ano, caminho))
    for lista in sites.values():
        lista.sort(key=lambda item: (item[0], str(item[1])))
    return sites, sem_ano


class Command(BaseCommand):
    help = 'Limpa o córpus local (EXC e NEO) e grava um arquivo por site e ano.'

    def add_arguments(self, parser):
        parser.add_argument('--origem', default=str(ORIGEM))
        parser.add_argument('--destino', default=str(DESTINO))

    def handle(self, *args, origem, destino, **options):
        origem, destino = Path(origem), Path(destino)
        sites, sem_ano = arquivos_por_site(origem)
        if not sites:
            raise CommandError(f'Nenhum arquivo em {origem}/EXC ou {origem}/NEO.')
        for caminho in sem_ano:
            self.stderr.write(f'Sem ano no caminho, ignorado: {caminho}')

        destino.mkdir(parents=True, exist_ok=True)
        relatorio = [('site', 'ano', 'arquivos', 'palavras_origem', 'palavras_limpas')]
        for site, arquivos in sorted(sites.items()):
            dedup = Deduplicador()
            por_ano = collections.defaultdict(lambda: [0, 0, 0])
            (destino / site).mkdir(exist_ok=True)
            # Os arquivos vêm em ordem de ano: um arquivo de saída por ano.
            for ano, do_ano in itertools.groupby(arquivos, key=lambda item: item[0]):
                contagem = por_ano[ano]
                arquivo_ano = destino / site / f'{ano}.txt'
                with open(arquivo_ano, 'w', encoding='utf-8', newline='\n') as saida:
                    for _ano, caminho in do_ano:
                        contagem[0] += 1
                        with open(caminho, encoding='utf-8', errors='replace') as f:
                            linhas = list(f)
                        contagem[1] += sum(len(linha.split()) for linha in linhas)
                        for paragrafo in paragrafos(linhas):
                            limpo = dedup.filtrar(paragrafo)
                            if limpo:
                                saida.write(limpo + '\n')
                                contagem[2] += len(limpo.split())

            antes = sum(c[1] for c in por_ano.values())
            depois = sum(c[2] for c in por_ano.values())
            for ano, (n, a, d) in sorted(por_ano.items()):
                relatorio.append((site, ano, n, a, d))
            self.stdout.write(
                f'{site}: {len(arquivos)} arquivos, {antes} -> {depois} palavras '
                f'({dedup.repetidas} frases repetidas removidas)'
            )

        with open(destino / 'relatorio.tsv', 'w', encoding='utf-8', newline='\n') as f:
            for linha in relatorio:
                f.write('\t'.join(map(str, linha)) + '\n')
        self.stdout.write(self.style.SUCCESS(f'Córpus limpo em {destino}'))
