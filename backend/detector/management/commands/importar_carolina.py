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
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.corpus import TOKEN
from detector.derivados import DERIVADOS, Derivador

REPOSITORIO = 'carolina-c4ai/corpus-carolina'
API = 'https://huggingface.co/api/datasets/{repo}/tree/{versao}/corpus?recursive=true'
ARQUIVO = 'https://huggingface.co/datasets/{repo}/resolve/{versao}/{caminho}'
DOWNLOAD = DERIVADOS.parent / 'carolina'
NS = '{http://www.tei-c.org/ns/1.0}'
AGENTE = 'neoscopio-pesquisa (corpus linguistico academico)'
PAUSA = 2  # segundos entre downloads
TAXONOMIAS = {
    'datasets_and_other_corpora': 'DAT', 'judicial_branch': 'JUD',
    'legislative_branch': 'LEG', 'public_domain_works': 'PUB', 'social_media': 'SOC',
    'university_domains': 'UNI', 'wikis': 'WIK',
}


def espera(erro, tentativa):
    """Segundos até a próxima tentativa: o Retry-After do servidor, se houver."""
    if isinstance(erro, urllib.error.HTTPError) and erro.headers.get('Retry-After', '').isdigit():
        return int(erro.headers['Retry-After']) + 5
    return min(30 * 2 ** tentativa, 1800)


def baixar_json(url, tentativas=12, dormir=time.sleep):
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    for tentativa in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=120) as resposta:
                return json.load(resposta)
        except (OSError, urllib.error.URLError) as erro:
            if tentativa == tentativas - 1:
                raise
            dormir(espera(erro, tentativa))
    raise ValueError('tentativas precisa ser pelo menos 1')


def baixar_arquivo(url, destino, tamanho, tentativas=12, dormir=time.sleep):
    if destino.exists() and destino.stat().st_size == tamanho:
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix('.parcial')
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    for tentativa in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=300) as resposta, \
                    open(parcial, 'wb') as f:
                while bloco := resposta.read(1 << 20):
                    f.write(bloco)
            parcial.replace(destino)
            return
        except (OSError, urllib.error.URLError) as erro:
            if tentativa == tentativas - 1:
                raise
            dormir(espera(erro, tentativa))
    raise ValueError('tentativas precisa ser pelo menos 1')


def gravar_parcial(caminho, contagens, licencas):
    """Contagens de um arquivo do Carolina, para retomar sem reprocessar."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix('.tmp')
    with gzip.open(temporario, 'wt', encoding='utf-8', newline='\n') as f:
        for (fonte, ano), contagem in contagens.items():
            for forma, n in contagem.items():
                f.write(f'P\t{fonte}\t{ano}\t{forma}\t{n}\n')
        for (fonte, ano), contagem in licencas.items():
            for licenca, n in contagem.items():
                f.write(f'L\t{fonte}\t{ano}\t{licenca}\t{n}\n')
    temporario.replace(caminho)


def ler_parcial(caminho, contagens, licencas):
    with gzip.open(caminho, 'rt', encoding='utf-8') as f:
        for linha in f:
            tipo, fonte, ano, chave, n = linha.rstrip('\n').split('\t')
            destino = contagens if tipo == 'P' else licencas
            destino[(fonte, int(ano))][chave] += int(n)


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
            # A lista fica guardada: a API do Hugging Face limita os pedidos.
            cache = Path(download) / f'lista-{versao}.json'
            if cache.exists():
                lista = json.loads(cache.read_text(encoding='utf-8'))
            else:
                lista = baixar_json(API.format(repo=REPOSITORIO, versao=versao))
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(lista), encoding='utf-8')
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

        parciais = Path(download) / 'parciais'
        contagens = collections.defaultdict(collections.Counter)
        licencas = collections.defaultdict(collections.Counter)
        for n, (local, url, tamanho) in enumerate(tarefas, 1):
            parcial = parciais / (local.name + '.tsv.gz')
            if parcial.exists():
                ler_parcial(parcial, contagens, licencas)
                self.stdout.write(f'[{n}/{len(tarefas)}] {local.name}: já processado')
                continue
            if url:
                if not (local.exists() and local.stat().st_size == tamanho):
                    time.sleep(PAUSA)
                baixar_arquivo(url, local, tamanho)
            fonte = nome_da_fonte(local.relative_to(download)) if url else nome_da_fonte(
                Path('corpus', 'arquivo', local.name))
            deste = collections.defaultdict(collections.Counter)
            licencas_deste = collections.defaultdict(collections.Counter)
            docs = 0
            for ano, licenca, paragrafos in documentos(local):
                contagem = deste[(fonte, ano)]
                for paragrafo in paragrafos:
                    contagem.update(t.lower() for t in TOKEN.findall(paragrafo)
                                    if len(t) <= 100)
                licencas_deste[(fonte, ano)][licenca] += 1
                docs += 1
            gravar_parcial(parcial, deste, licencas_deste)
            for chave, contagem in deste.items():
                contagens[chave].update(contagem)
            for chave, contagem in licencas_deste.items():
                licencas[chave].update(contagem)
            self.stdout.write(f'[{n}/{len(tarefas)}] {local.name}: {docs} documentos ({fonte})',
                              ending='\n')
            self.stdout.flush()
            if url and apagar_download:
                local.unlink()

        for (fonte, ano), contagem in sorted(contagens.items()):
            derivador = Derivador(fonte, ano, set(), licenca='Carolina ' + versao,
                                  partes={'palavras'})
            derivador.palavras = contagem
            derivador.gravar(Path(destino))
            with open(Path(destino) / fonte / str(ano) / 'licencas.tsv', 'w', encoding='utf-8',
                      newline='\n') as f:
                for licenca, docs in licencas[(fonte, ano)].most_common():
                    f.write(f'{licenca}\t{docs}\n')
        total = sum(sum(c.values()) for c in contagens.values())
        self.stdout.write(self.style.SUCCESS(
            f'{len(contagens)} pacotes, {total} palavras -> {destino}'
        ))
