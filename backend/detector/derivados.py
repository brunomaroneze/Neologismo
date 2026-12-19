"""Pacotes derivados do córpus: o que fica quando o texto não pode ficar.

Alguns sites (Veja, Terra) autorizam a extração, mas não o armazenamento
permanente dos textos. Deles guardamos só dados derivados, um pacote por
fonte e ano, em DERIVADOS/<FONTE>/<ano>/:

- meta.json: fonte, ano, palavras, parágrafos, licença, data e parâmetros;
- palavras.tsv.gz: forma (minúsculas) e ocorrências;
- ngramas.tsv.gz: bigramas e trigramas candidatos (regra de corpus.ngramas),
  com ocorrências, ocorrências em parágrafos que têm maiúsculas e, dessas,
  quantas com as palavras de conteúdo em maiúscula inicial;
- contextos.tsv.gz: uma janela curta (±JANELA_CONTEXTO caracteres) da
  primeira ocorrência de cada forma candidata a neologismo: em minúsculas,
  com 4+ letras e fora da lista do IME-USP. Não guarda contexto de palavras
  do dicionário, para que os fragmentos não reconstituam o texto;
- coocorrencias.npz: coocorrências numa janela de ±JANELA_COOC palavras,
  só entre formas com MIN_FREQ_COOC+ ocorrências no pacote (vocabulário
  próprio do pacote, guardado junto). Matriz simétrica: só o triângulo de
  cima. Soma-se entre pacotes pelo vocabulário, para montar vetores de
  qualquer período.

Nada disso permite recompor o texto: contagens não guardam a ordem, e os
contextos são fragmentos de palavras raras.
"""

import collections
import datetime
import gzip
import json
from pathlib import Path

import numpy as np

from .corpus import LIMPO, TOKEN, eh_conteudo, ngramas, trechos

DERIVADOS = LIMPO.parent / 'derivados'
IME = Path(__file__).resolve().parent / 'dados' / 'ime-usp.txt.gz'
JANELA_CONTEXTO = 60
JANELA_COOC = 4
MIN_FREQ_COOC = 10
VERSAO = 1
COMPLETO = frozenset({'palavras', 'ngramas', 'contextos', 'coocorrencias'})


def ler_ime():
    with gzip.open(IME, 'rt', encoding='utf-8') as f:
        return {linha.strip().lower() for linha in f if linha.strip()}


class Derivador:
    """Acumula as contagens de um pacote (uma fonte, um ano)."""

    def __init__(self, fonte, ano, dicionario, licenca='', partes=COMPLETO):
        self.fonte, self.ano, self.licenca = fonte, ano, licenca
        self.partes = frozenset(partes)
        self.dicionario = dicionario
        self.palavras = collections.Counter()
        # n-grama -> [ocorrências, em parágrafos com caixa, em maiúsculas]
        self.ngramas = collections.defaultdict(lambda: [0, 0, 0])
        self.contextos = {}
        self.paragrafos_ = []  # ids por parágrafo, para as coocorrências
        self.n_paragrafos = 0

    def adicionar(self, paragrafo):
        self.n_paragrafos += 1
        tem_caixa = paragrafo != paragrafo.lower()
        for achado in TOKEN.finditer(paragrafo):
            token = achado.group()
            forma = token.lower()
            if len(forma) > 100:
                continue
            self.palavras[forma] += 1
            candidata = token == forma and len(forma) >= 4 and forma not in self.dicionario
            if candidata and 'contextos' in self.partes and forma not in self.contextos:
                inicio = max(0, achado.start() - JANELA_CONTEXTO)
                self.contextos[forma] = paragrafo[inicio:achado.end() + JANELA_CONTEXTO].strip()
        if 'coocorrencias' in self.partes:
            self.paragrafos_.append([t.lower() for t in TOKEN.findall(paragrafo)])
        if 'ngramas' not in self.partes:
            return
        for palavras in trechos(paragrafo):
            formas = [p.lower() for p in palavras]
            for i, j in ngramas(formas):
                contagem = self.ngramas[' '.join(formas[i:j])]
                contagem[0] += 1
                if tem_caixa:
                    contagem[1] += 1
                    if all(p[0].isupper() for p in palavras[i:j] if eh_conteudo(p.lower())):
                        contagem[2] += 1

    def coocorrencias(self):
        vocab = sorted(f for f, n in self.palavras.items() if n >= MIN_FREQ_COOC)
        indice = {f: i for i, f in enumerate(vocab)}
        ids = []
        for formas in self.paragrafos_:
            ids.extend(indice.get(f, -1) for f in formas)
            ids.extend([-1] * JANELA_COOC)
        arr = np.asarray(ids, dtype=np.int32)
        lin, col = [], []
        for k in range(1, JANELA_COOC + 1):
            a, b = arr[:-k], arr[k:]
            ok = (a >= 0) & (b >= 0)
            lin.append(np.minimum(a[ok], b[ok]))
            col.append(np.maximum(a[ok], b[ok]))
        if lin:
            chave = np.concatenate(lin).astype(np.int64) * len(vocab) + np.concatenate(col)
            unicos, contagens = np.unique(chave, return_counts=True)
        else:
            unicos = contagens = np.array([], dtype=np.int64)
        return vocab, (unicos // max(len(vocab), 1)).astype(np.int32), \
            (unicos % max(len(vocab), 1)).astype(np.int32), contagens.astype(np.uint32)

    def gravar(self, destino=DERIVADOS):
        pasta = Path(destino) / self.fonte / str(self.ano)
        pasta.mkdir(parents=True, exist_ok=True)

        def tsv(nome, linhas):
            with gzip.open(pasta / nome, 'wt', encoding='utf-8', newline='\n') as f:
                for linha in linhas:
                    f.write('\t'.join(map(str, linha)) + '\n')

        tsv('palavras.tsv.gz', sorted(self.palavras.items()))
        if 'ngramas' in self.partes:
            tsv('ngramas.tsv.gz', ((k, *v) for k, v in sorted(self.ngramas.items())))
        if 'contextos' in self.partes:
            tsv('contextos.tsv.gz', sorted(self.contextos.items()))
        if 'coocorrencias' in self.partes:
            vocab, lin, col, n = self.coocorrencias()
            np.savez_compressed(pasta / 'coocorrencias.npz', vocab=np.array(vocab), linha=lin,
                                coluna=col, n=n)
        meta = {
            'fonte': self.fonte, 'ano': self.ano, 'licenca': self.licenca,
            'palavras': sum(self.palavras.values()), 'formas': len(self.palavras),
            'paragrafos': self.n_paragrafos, 'gerado_em': datetime.date.today().isoformat(),
            'versao': VERSAO, 'janela_contexto': JANELA_CONTEXTO, 'janela_cooc': JANELA_COOC,
            'min_freq_cooc': MIN_FREQ_COOC, 'partes': sorted(self.partes),
        }
        (pasta / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                         encoding='utf-8')
        return meta


def pacotes(origem=DERIVADOS, fontes=None, ate=None, desde=None):
    """[(fonte, ano, pasta)] dos pacotes que existem, filtrados por fonte e ano."""
    lista = []
    for pasta_fonte in sorted(p for p in Path(origem).iterdir() if p.is_dir()):
        if fontes and pasta_fonte.name not in fontes:
            continue
        for pasta in sorted(p for p in pasta_fonte.iterdir() if p.is_dir() and p.name.isdigit()):
            ano = int(pasta.name)
            if (ate is None or ano <= ate) and (desde is None or ano >= desde):
                lista.append((pasta_fonte.name, ano, pasta))
    return lista


def ler_palavras(pasta):
    with gzip.open(Path(pasta) / 'palavras.tsv.gz', 'rt', encoding='utf-8') as f:
        for linha in f:
            forma, n = linha.rstrip('\n').split('\t')
            yield forma, int(n)
