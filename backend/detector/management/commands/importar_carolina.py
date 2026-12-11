"""Baixa o Corpus Carolina e grava as contagens de palavras por fonte e ano.

    python manage.py importar_carolina [--versao v2.0.1] [--taxonomias wik leg ...]
                                       [--download PASTA] [--apagar-download]

O Carolina (LaViHD/C4AI-USP; Crespo et al., 2023) reúne textos de licença
aberta do português brasileiro contemporâneo, em TEI, com a data de
publicação, a licença e a URL de cada documento:
https://huggingface.co/datasets/carolina-c4ai/corpus-carolina

Cada documento entra no pacote CAROLINA_<TAXONOMIA>_<VARIEDADE>/<ano>
(ex.: CAROLINA_WIK_PT/2021). O ano é o da publicação do documento; sem ela,
o do download pelo projeto Carolina. Só as contagens de palavras são
gravadas (detector/derivados.py), com um licencas.tsv por pacote (licença ->
documentos). Os textos ficam no Hugging Face, numa versão fixa: n-gramas e
coocorrências podem ser recalculados relendo os arquivos.
"""

import collections
import gzip
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.derivados import DERIVADOS, Derivador

REPOSITORIO = 'carolina-c4ai/corpus-carolina'
API = 'https://huggingface.co/api/datasets/{repo}/tree/{versao}/corpus?recursive=true'
ARQUIVO = 'https://huggingface.co/datasets/{repo}/resolve/{versao}/{caminho}'
DOWNLOAD = DERIVADOS.parent / 'carolina'
NS = '{http://www.tei-c.org/ns/1.0}'
AGENTE = 'neoscopio-pesquisa (corpus linguistico academico)'
TAXONOMIAS = {
    'datasets_and_other_corpora': 'DAT', 'judicial_branch': 'JUD',
    'legislative_branch': 'LEG', 'public_domain_works': 'PUB', 'social_media': 'SOC',
    'university_domains': 'UNI', 'wikis': 'WIK',
}


def baixar_json(url):
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    with urllib.request.urlopen(pedido, timeout=120) as resposta:
        return json.load(resposta)


def baixar_arquivo(url, destino, tamanho):
    if destino.exists() and destino.stat().st_size == tamanho:
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix('.parcial')
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    with urllib.request.urlopen(pedido, timeout=300) as resposta, open(parcial, 'wb') as f:
        while bloco := resposta.read(1 << 20):
            f.write(bloco)
    parcial.replace(destino)


def nome_da_fonte(caminho):
    """corpus/wikis/pt/WIKaa.xml.gz -> CAROLINA_WIK_PT."""
    partes = Path(caminho).parts
    sigla = TAXONOMIAS.get(partes[1], partes[1][:3].upper())
    variedade = partes[2].replace('-', '').upper() if len(partes) > 3 else 'BR'
    return f'CAROLINA_{sigla}_{variedade}'


def documentos(arquivo):
    """(ano, licença, texto) de cada documento de um .xml.gz do Carolina."""
    with gzip.open(arquivo, 'rb') as f:
        for _evento, elemento in ET.iterparse(f, events=('end',)):
            if elemento.tag != NS + 'TEI':
                continue
            cabecalho = elemento.find(NS + 'teiHeader')
            fonte = cabecalho.find(f'.//{NS}biblFull')
            ano = None
            if fonte is not None:
                data = fonte.find(f'.//{NS}publicationStmt/{NS}date')
                if data is not None and (data.text or '')[:4].isdigit():
                    ano = int(data.text[:4])
            if ano is None:
                for data in cabecalho.iter(NS + 'date'):
                    if data.get('type') == 'Download' and (data.text or '')[:4].isdigit():
                        ano = int(data.text[:4])
            licenca = ''
            origem = fonte if fonte is not None else cabecalho
            elem_licenca = origem.find(f'.//{NS}license')
            if elem_licenca is not None:
                licenca = elem_licenca.get('target') or (elem_licenca.text or '').strip()[:200]
            corpo = elemento.find(NS + 'text')
            paragrafos = [] if corpo is None else [
                ''.join(p.itertext()).strip() for p in corpo.iter(NS + 'p')
            ]
            elemento.clear()
            if ano is not None:
                yield ano, licenca, [p for p in paragrafos if p]


class Command(BaseCommand):
    help = 'Baixa o Corpus Carolina e grava as contagens de palavras por fonte e ano.'

    def add_arguments(self, parser):
        parser.add_argument('--versao', default='v2.0.1')
        parser.add_argument('--taxonomias', nargs='*', default=None,
                            help='Siglas (DAT, JUD, LEG, PUB, SOC, UNI, WIK). Padrão: todas.')
        parser.add_argument('--download', default=str(DOWNLOAD))
        parser.add_argument('--destino', default=str(DERIVADOS))
        parser.add_argument('--apagar-download', action='store_true',
                            help='Apaga cada .xml.gz depois de processado.')
        parser.add_argument('--arquivos', nargs='*', default=None,
                            help='Processa estes .xml.gz locais em vez de baixar (para testes).')

    def handle(self, *args, versao, taxonomias, download, destino, apagar_download, arquivos,
               **options):
        if arquivos:
            tarefas = [(Path(a), None, None) for a in arquivos]
        else:
            lista = baixar_json(API.format(repo=REPOSITORIO, versao=versao))
            tarefas = []
            for item in lista:
                caminho = item['path']
                if item['type'] != 'file' or not caminho.endswith('.xml.gz'):
                    continue
                if taxonomias and nome_da_fonte(caminho).split('_')[1] not in taxonomias:
                    continue
                url = ARQUIVO.format(repo=REPOSITORIO, versao=versao, caminho=caminho)
                tarefas.append((Path(download) / caminho, url, item['size']))
            if not tarefas:
                raise CommandError('Nenhum arquivo do Carolina para processar.')

        derivadores = {}
        licencas = collections.defaultdict(collections.Counter)
        for n, (local, url, tamanho) in enumerate(tarefas, 1):
            if url:
                baixar_arquivo(url, local, tamanho)
            fonte = nome_da_fonte(local.relative_to(download)) if url else nome_da_fonte(
                Path('corpus', 'arquivo', local.name))
            docs = 0
            for ano, licenca, paragrafos in documentos(local):
                chave = (fonte, ano)
                if chave not in derivadores:
                    derivadores[chave] = Derivador(fonte, ano, set(), licenca='Carolina ' + versao,
                                                   partes={'palavras'})
                for paragrafo in paragrafos:
                    derivadores[chave].adicionar(paragrafo)
                licencas[chave][licenca] += 1
                docs += 1
            self.stdout.write(f'[{n}/{len(tarefas)}] {local.name}: {docs} documentos ({fonte})')
            if url and apagar_download:
                local.unlink()

        for (fonte, ano), derivador in sorted(derivadores.items()):
            derivador.gravar(Path(destino))
            with open(Path(destino) / fonte / str(ano) / 'licencas.tsv', 'w', encoding='utf-8',
                      newline='\n') as f:
                for licenca, docs in licencas[(fonte, ano)].most_common():
                    f.write(f'{licenca}\t{docs}\n')
        total = sum(sum(d.palavras.values()) for d in derivadores.values())
        self.stdout.write(self.style.SUCCESS(
            f'{len(derivadores)} pacotes, {total} palavras -> {destino}'
        ))
