"""Coleta de textos de fontes que autorizam a reprodução.

Cada fonte tem um tipo de acesso e uma política de armazenamento:

- armazenar=True (licença permite guardar o texto): as matérias ficam em
  COLETA/<FONTE>/<ano>-<mês>.jsonl, uma por linha (id, url, data, título,
  texto). Pacotes, n-gramas e vetores podem ser refeitos a qualquer momento;
- armazenar=False (extração autorizada, armazenamento não): ainda não
  implementado. A coleta terá de gravar num arquivo temporário, gerar o
  pacote derivado do mês e apagar o texto (ver TAREFAS.md).

Tipos de acesso implementados:
- 'wordpress': API REST do WordPress (/wp-json/wp/v2/posts), que devolve o
  texto, a data e o link de cada matéria, sem raspar HTML.

O robô se identifica no User-Agent e espera PAUSA segundos entre pedidos
(ou o Crawl-delay do robots.txt, se maior).
"""

import datetime
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .corpus import LIMPO

COLETA = Path(os.environ.get('NEOSCOPIO_COLETA', LIMPO.parent / 'coleta'))
AGENTE = 'NeoscopioBot/1.0 (pesquisa academica em neologia; +https://www.neoscopio.com.br)'
INICIO_PADRAO = datetime.date(2022, 1, 1)

FONTES = {
    'PUBLICA': {
        'tipo': 'wordpress', 'base': 'https://apublica.org', 'armazenar': True,
        'pausa': 2, 'licenca': 'Agência Pública: republicação livre (Creative Commons).',
    },
    'JORNAL_USP': {
        'tipo': 'wordpress', 'base': 'https://jornal.usp.br', 'armazenar': True,
        'pausa': 2, 'licenca': 'Jornal da USP: reprodução livre com citação do veículo e do autor.',
    },
}

BLOCOS = {'p', 'h2', 'h3', 'h4', 'li', 'blockquote'}
IGNORAR = {'script', 'style', 'figcaption', 'figure', 'iframe', 'noscript', 'aside'}
GRAMATICAIS_PT = {'de', 'que', 'não', 'para', 'com', 'uma', 'os', 'no', 'na', 'do', 'da', 'em'}


class ExtratorTexto(HTMLParser):
    """Parágrafos de um trecho de HTML (conteúdo de post do WordPress)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragrafos, self.atual = [], []
        self.ignorando = 0
        self.no_bloco = 0

    def handle_starttag(self, tag, attrs):
        if tag in IGNORAR:
            self.ignorando += 1
        elif tag in BLOCOS:
            self._fechar()
            self.no_bloco += 1
        elif tag == 'br':
            self.atual.append(' ')

    def handle_endtag(self, tag):
        if tag in IGNORAR:
            self.ignorando = max(0, self.ignorando - 1)
        elif tag in BLOCOS:
            self._fechar()
            self.no_bloco = max(0, self.no_bloco - 1)

    def handle_data(self, data):
        if not self.ignorando and self.no_bloco:
            self.atual.append(data)

    def _fechar(self):
        texto = re.sub(r'\s+', ' ', ''.join(self.atual)).strip()
        if texto:
            self.paragrafos.append(texto)
        self.atual = []

    @classmethod
    def extrair(cls, trecho):
        extrator = cls()
        extrator.feed(trecho)
        extrator.close()
        extrator._fechar()
        return extrator.paragrafos


def parece_portugues(texto):
    palavras = re.findall(r'\w+', texto.lower())[:300]
    if len(palavras) < 20:
        return False
    return sum(p in GRAMATICAIS_PT for p in palavras) / len(palavras) >= 0.08


class Arquivo:
    """Matérias já coletadas de uma fonte (para não repetir) e gravação."""

    def __init__(self, fonte, raiz=None):
        self.pasta = Path(raiz or COLETA) / fonte
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.ids = set()
        self.ultima_data = None
        for caminho in sorted(self.pasta.glob('*.jsonl')):
            with open(caminho, encoding='utf-8') as f:
                for linha in f:
                    materia = json.loads(linha)
                    self.ids.add(materia['id'])
                    if self.ultima_data is None or materia['data'] > self.ultima_data:
                        self.ultima_data = materia['data']

    def gravar(self, materia):
        if materia['id'] in self.ids:
            return False
        nome = materia['data'][:7] + '.jsonl'
        with open(self.pasta / nome, 'a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(materia, ensure_ascii=False) + '\n')
        self.ids.add(materia['id'])
        if self.ultima_data is None or materia['data'] > self.ultima_data:
            self.ultima_data = materia['data']
        return True


def pedir_json(url, tentativas=3):
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    for tentativa in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as resposta:
                return json.load(resposta), dict(resposta.headers)
        except urllib.error.HTTPError as erro:
            if erro.code == 400:  # página além da última
                return [], {}
            if tentativa == tentativas - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if tentativa == tentativas - 1:
                raise
        time.sleep(30 * (tentativa + 1))
    return [], {}


def coletar_wordpress(fonte, config, arquivo, desde, ate=None, pausa=None, log=print,
                      pedir=pedir_json, dormir=time.sleep):
    """Percorre os posts em ordem de data, de `desde` até `ate` (ou hoje)."""
    pausa = config['pausa'] if pausa is None else pausa
    params = {
        'after': f'{desde.isoformat()}T00:00:00', 'orderby': 'date', 'order': 'asc',
        'per_page': 100, '_fields': 'id,date,link,title,content',
    }
    if ate:
        params['before'] = f'{ate.isoformat()}T00:00:00'
    novas = pagina = 0
    while True:
        pagina += 1
        url = f"{config['base']}/wp-json/wp/v2/posts?" + urllib.parse.urlencode(
            {**params, 'page': pagina})
        posts, cabecalhos = pedir(url)
        if not posts:
            break
        for post in posts:
            paragrafos = ExtratorTexto.extrair(post['content']['rendered'])
            texto = '\n'.join(paragrafos)
            if not parece_portugues(texto):
                continue
            materia = {
                'id': f"{fonte}-{post['id']}", 'url': post['link'], 'data': post['date'],
                'titulo': html.unescape(re.sub('<[^>]+>', '', post['title']['rendered'])),
                'texto': texto, 'coletado_em': datetime.date.today().isoformat(),
            }
            novas += arquivo.gravar(materia)
        total_paginas = int(cabecalhos.get('X-WP-TotalPages') or cabecalhos.get(
            'x-wp-totalpages') or pagina)
        log(f'{fonte}: página {pagina}/{total_paginas}, {novas} matérias novas')
        if pagina >= total_paginas:
            break
        dormir(pausa)
    return novas


COLETORES = {'wordpress': coletar_wordpress}
