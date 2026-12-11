"""Teste de detecção de mudança de sentido entre o córpus de exclusão e o de estudo.

    python manage.py mudanca_semantica [--ate 2019] [--vocabulario 30000]
                                       [--min-freq 200] [--janela 4] [--dim 300]

Para cada córpus, monta vetores de palavras por PPMI + SVD (Levy, Goldberg e
Dagan, 2015), que Hamilton, Leskovec e Jurafsky (2016) usaram para mudança
semântica diacrônica. O vocabulário é o mesmo nos dois córpus: as palavras
com pelo menos --min-freq ocorrências em cada um.

Duas medidas por palavra:
- sobreposicao: quantos dos --vizinhos vizinhos mais próximos (padrão: 20) são os mesmos nos dois
  córpus (Gonen et al., 2020). Não depende de alinhar os espaços; quanto
  menor, maior a mudança. É a ordem da saída;
- distancia: distância do cosseno depois de alinhar o espaço da exclusão ao
  do estudo (Procrustes ortogonal).

Cautelas: a diferença de assuntos entre os períodos (pandemia, eleições) e
de sites entre os córpus também muda vizinhanças. A lista é ponto de partida
para validação manual, não resultado.
"""

import collections
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand, CommandError
from scipy import sparse
from scipy.linalg import orthogonal_procrustes
from scipy.sparse.linalg import svds

from detector.corpus import ANO_CORTE, LIMPO, RESULTADOS, TOKEN, arquivos, linhas

LOTE = 20_000_000  # ids por lote na contagem de coocorrências


def frequencias(lista):
    contagem = collections.Counter()
    for _site, _ano, caminho in lista:
        for linha in linhas(caminho):
            contagem.update(t.lower() for t in TOKEN.findall(linha))
    return contagem


def coocorrencias(lista, indice, janela):
    """Matriz esparsa de coocorrências numa janela de ±janela palavras."""
    v = len(indice)
    total = sparse.csr_matrix((v, v), dtype=np.float32)
    separador = [-1] * janela
    ids = []

    def acumular(ids):
        arr = np.asarray(ids, dtype=np.int32)
        linhas_, colunas = [], []
        for k in range(1, janela + 1):
            a, b = arr[:-k], arr[k:]
            ok = (a >= 0) & (b >= 0)
            linhas_ += [a[ok], b[ok]]
            colunas += [b[ok], a[ok]]
        lin, col = np.concatenate(linhas_), np.concatenate(colunas)
        dados = np.ones(len(lin), dtype=np.float32)
        return sparse.csr_matrix((dados, (lin, col)), shape=(v, v))

    for _site, _ano, caminho in lista:
        for linha in linhas(caminho):
            ids.extend(indice.get(t.lower(), -1) for t in TOKEN.findall(linha))
            ids.extend(separador)
            if len(ids) >= LOTE:
                total = total + acumular(ids)
                ids = []
    if ids:
        total = total + acumular(ids)
    return total


def vetores(matriz, dim):
    """PPMI com suavização dos contextos (alfa 0,75) e SVD truncada."""
    matriz = matriz.tocsr()
    total = matriz.sum()
    linha = np.asarray(matriz.sum(axis=1)).ravel()
    contexto = np.asarray(matriz.sum(axis=0)).ravel() ** 0.75
    contexto /= contexto.sum()
    coo = matriz.tocoo()
    pmi = np.log(coo.data / total) - np.log(linha[coo.row] / total) - np.log(contexto[coo.col])
    positivos = pmi > 0
    ppmi = sparse.csr_matrix(
        (pmi[positivos].astype(np.float32), (coo.row[positivos], coo.col[positivos])),
        shape=matriz.shape,
    )
    u, s, _ = svds(ppmi, k=dim)
    emb = u * np.sqrt(s)
    normas = np.linalg.norm(emb, axis=1, keepdims=True)
    return emb / np.where(normas == 0, 1, normas)


def vizinhos(emb, k):
    """Índices dos k vizinhos mais próximos (sem a própria palavra)."""
    resultado = np.empty((len(emb), k), dtype=np.int32)
    for inicio in range(0, len(emb), 2000):
        sim = emb[inicio:inicio + 2000] @ emb.T
        linhas_ = np.arange(len(sim))
        sim[linhas_, inicio + linhas_] = -np.inf
        melhores = np.argpartition(-sim, k, axis=1)[:, :k]
        ordem = np.argsort(-np.take_along_axis(sim, melhores, axis=1), axis=1)
        resultado[inicio:inicio + 2000] = np.take_along_axis(melhores, ordem, axis=1)
    return resultado


class Command(BaseCommand):
    help = 'Ordena palavras pela mudança de vizinhança semântica entre os córpus.'

    def add_arguments(self, parser):
        parser.add_argument('--origem', default=str(LIMPO))
        parser.add_argument('--ate', type=int, default=ANO_CORTE)
        parser.add_argument('--vocabulario', type=int, default=30000)
        parser.add_argument('--min-freq', type=int, default=200)
        parser.add_argument('--janela', type=int, default=4)
        parser.add_argument('--dim', type=int, default=300)
        parser.add_argument('--vizinhos', dest='vizinhos_k', type=int, default=20)
        parser.add_argument('--saida', default=str(RESULTADOS / 'mudanca-semantica.tsv'))

    def handle(self, *args, origem, ate, vocabulario, min_freq, janela, dim, vizinhos_k, saida,
               **options):
        exclusao = arquivos(origem, ate=ate)
        estudo = arquivos(origem, desde=ate + 1)
        if not exclusao or not estudo:
            raise CommandError(f'É preciso haver textos até {ate} e depois de {ate} em {origem}.')

        self.stdout.write('Contando frequências...')
        freq_exc, freq_neo = frequencias(exclusao), frequencias(estudo)
        comuns = [p for p in freq_exc if freq_exc[p] >= min_freq and freq_neo[p] >= min_freq]
        comuns.sort(key=lambda p: -min(freq_exc[p], freq_neo[p]))
        vocab = comuns[:vocabulario]
        indice = {p: i for i, p in enumerate(vocab)}
        self.stdout.write(f'Vocabulário: {len(vocab)} palavras.')
        if len(vocab) <= max(dim, vizinhos_k):
            raise CommandError('Vocabulário pequeno demais para a dimensão pedida.')

        espacos = []
        for nome, lista in (('exclusão', exclusao), ('estudo', estudo)):
            self.stdout.write(f'Coocorrências e vetores: {nome}...')
            espacos.append(vetores(coocorrencias(lista, indice, janela), dim))
        emb_exc, emb_neo = espacos

        rotacao, _ = orthogonal_procrustes(emb_exc, emb_neo)
        distancia = 1 - np.sum((emb_exc @ rotacao) * emb_neo, axis=1)
        viz_exc, viz_neo = vizinhos(emb_exc, vizinhos_k), vizinhos(emb_neo, vizinhos_k)
        sobreposicao = np.array([
            len(set(a) & set(b)) for a, b in zip(viz_exc, viz_neo, strict=True)
        ])

        ordem = np.lexsort((-distancia, sobreposicao))
        Path(saida).parent.mkdir(parents=True, exist_ok=True)
        with open(saida, 'w', encoding='utf-8', newline='\n') as f:
            f.write('palavra\tfreq_exclusao\tfreq_estudo\tsobreposicao\tdistancia\t'
                    'vizinhos_exclusao\tvizinhos_estudo\n')
            for i in ordem:
                p = vocab[i]
                f.write(
                    f'{p}\t{freq_exc[p]}\t{freq_neo[p]}\t{sobreposicao[i]}\t{distancia[i]:.3f}\t'
                    f'{", ".join(vocab[j] for j in viz_exc[i][:10])}\t'
                    f'{", ".join(vocab[j] for j in viz_neo[i][:10])}\n'
                )
        self.stdout.write(self.style.SUCCESS(f'{len(vocab)} palavras -> {saida}'))
