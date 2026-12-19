"""Lista bigramas e trigramas que surgiram ou cresceram no córpus de estudo.

    python manage.py expressoes_recentes [--ate 2019] [--minimo 10] [--min-sites 2]
                                        [--razao 2] [--partes 2] [--saida ARQUIVO]

Compara o córpus de estudo (textos depois de --ate) com o de exclusão (até
--ate), ambos lidos do córpus limpo. Candidatos: sequências de 2 ou 3
palavras sem pontuação no meio, com palavras de conteúdo nas pontas; o meio
de um trigrama pode ser uma palavra de ligação ("fim de semana").

Duas passagens:
1. conta os n-gramas do córpus de estudo e guarda os que ocorrem pelo menos
   --minimo vezes. Com --partes N, a contagem é feita em N rodadas (cada uma
   com 1/N dos n-gramas), para caber na memória;
2. para esses candidatos, conta as ocorrências por ano, site e caixa em
   todo o córpus (estudo e exclusão).

Saída (TSV, ordenada por log-likelihood), uma linha por expressão:
- ocorrências e frequência por milhão de palavras em cada córpus;
- razao: (por milhão no estudo + 0,1) / (por milhão na exclusão + 0,1);
- ll: log-likelihood da diferença entre os córpus (Rayson e Garside, 2000);
- pmi: associação entre as palavras no córpus de estudo (Church e Hanks, 1990);
- sites_estudo: em quantos sites aparece (1 site só costuma ser resto de
  página ou assunto de uma coluna);
- prop_maiusculas: proporção de ocorrências com todas as palavras de conteúdo
  em maiúscula inicial, contada só nos parágrafos que têm maiúsculas (UOL e
  IstoÉ recentes estão em minúsculas). Perto de 1, é nome próprio;
- situacao: "nova" se não ocorre no córpus de exclusão; senão "em alta";
- anos: ocorrências por ano no córpus de estudo.
"""

import collections
import math
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.corpus import (
    ANO_CORTE,
    LIMPO,
    RESULTADOS,
    arquivos,
    eh_conteudo,
    linhas,
    ngramas,
    trechos,
)

SUAVIZACAO = 0.1  # por milhão de palavras, para a razão entre frequências


def paragrafos_em_formas(lista):
    """Para cada parágrafo: (ano, site, tem_caixa, [(palavras, formas), ...])."""
    for site, ano, caminho in lista:
        for paragrafo in linhas(caminho):
            tem_caixa = paragrafo != paragrafo.lower()
            yield ano, site, tem_caixa, [
                (palavras, [p.lower() for p in palavras]) for palavras in trechos(paragrafo)
            ]


def log_likelihood(a, b, total_a, total_b):
    """Log-likelihood de a ocorrências em total_a contra b em total_b."""
    esperado_a = total_a * (a + b) / (total_a + total_b)
    esperado_b = total_b * (a + b) / (total_a + total_b)
    ll = 0.0
    if a:
        ll += a * math.log(a / esperado_a)
    if b:
        ll += b * math.log(b / esperado_b)
    return 2 * ll


class Command(BaseCommand):
    help = 'Lista expressões multipalavra que surgiram ou cresceram no córpus de estudo.'

    def add_arguments(self, parser):
        parser.add_argument('--origem', default=str(LIMPO))
        parser.add_argument('--ate', type=int, default=ANO_CORTE,
                            help='Último ano do córpus de exclusão.')
        parser.add_argument('--minimo', type=int, default=10,
                            help='Ocorrências mínimas no córpus de estudo.')
        parser.add_argument('--min-sites', type=int, default=2)
        parser.add_argument('--razao', type=float, default=2.0,
                            help='Razão mínima entre as frequências por milhão.')
        parser.add_argument('--partes', type=int, default=2)
        parser.add_argument('--saida', default=str(RESULTADOS / 'expressoes-recentes.tsv'))

    def handle(self, *args, origem, ate, minimo, min_sites, razao, partes, saida, **options):
        estudo = arquivos(origem, desde=ate + 1)
        exclusao = arquivos(origem, ate=ate)
        if not estudo or not exclusao:
            raise CommandError(f'É preciso haver textos até {ate} e depois de {ate} em {origem}.')

        candidatos, unigramas, total_estudo = self.contar_estudo(estudo, minimo, partes)
        self.stdout.write(f'{len(candidatos)} candidatos com {minimo}+ ocorrências.')
        stats, total_exclusao = self.contar_candidatos(estudo + exclusao, candidatos, ate)

        linhas_saida = []
        for chave, (exc, caixa, maiusc, primeiro, sites, anos) in stats.items():
            neo = candidatos[chave]
            if len(sites) < min_sites:
                continue
            pm_neo = neo / total_estudo * 1e6
            pm_exc = exc / total_exclusao * 1e6
            r = (pm_neo + SUAVIZACAO) / (pm_exc + SUAVIZACAO)
            if r < razao:
                continue
            formas = chave.split()
            produto = math.prod(unigramas[f] for f in formas)
            pmi = math.log2(neo * total_estudo ** (len(formas) - 1) / produto)
            linhas_saida.append((
                log_likelihood(neo, exc, total_estudo, total_exclusao), chave, len(formas), neo,
                exc, pm_neo, pm_exc, r, pmi, len(sites), primeiro,
                maiusc / caixa if caixa else '', 'nova' if exc == 0 else 'em alta',
                ' '.join(f'{a}:{n}' for a, n in sorted(anos.items())),
            ))
        linhas_saida.sort(reverse=True)

        Path(saida).parent.mkdir(parents=True, exist_ok=True)
        with open(saida, 'w', encoding='utf-8', newline='\n') as f:
            f.write('expressao\tn\tocorr_estudo\tocorr_exclusao\tpor_milhao_estudo\t'
                    'por_milhao_exclusao\trazao\tll\tpmi\tsites_estudo\tprimeiro_ano\t'
                    'prop_maiusculas\tsituacao\tanos\n')
            for (ll, chave, n, neo, exc, pm_neo, pm_exc, r, pmi, sites, primeiro, prop,
                 situacao, anos) in linhas_saida:
                prop = f'{prop:.2f}' if prop != '' else ''
                f.write(f'{chave}\t{n}\t{neo}\t{exc}\t{pm_neo:.3f}\t{pm_exc:.3f}\t{r:.1f}\t'
                        f'{ll:.1f}\t{pmi:.2f}\t{sites}\t{primeiro}\t{prop}\t{situacao}\t{anos}\n')
        self.stdout.write(self.style.SUCCESS(
            f'{len(linhas_saida)} expressões (estudo: {total_estudo} palavras; '
            f'exclusão: {total_exclusao}) -> {saida}'
        ))

    def contar_estudo(self, estudo, minimo, partes):
        candidatos = {}
        unigramas = collections.Counter()
        total = 0
        for parte in range(partes):
            contagem = collections.Counter()
            for _ano, _site, _caixa, lista in paragrafos_em_formas(estudo):
                for _palavras, formas in lista:
                    if parte == 0:
                        unigramas.update(formas)
                        total += len(formas)
                    for i, j in ngramas(formas):
                        chave = ' '.join(formas[i:j])
                        if partes == 1 or hash(chave) % partes == parte:
                            contagem[chave] += 1
            candidatos.update((k, n) for k, n in contagem.items() if n >= minimo)
            self.stdout.write(f'Parte {parte + 1}/{partes}: {len(contagem)} n-gramas distintos.')
            del contagem
        return candidatos, unigramas, total

    def contar_candidatos(self, lista, candidatos, ate):
        # [ocorrências na exclusão, ocorrências em parágrafos com caixa,
        #  ocorrências em maiúscula, primeiro ano, sites no estudo, {ano: n} no estudo]
        stats = {}
        total_exclusao = 0
        for ano, site, tem_caixa, trechos_ in paragrafos_em_formas(lista):
            for palavras, formas in trechos_:
                if ano <= ate:
                    total_exclusao += len(formas)
                for i, j in ngramas(formas):
                    chave = ' '.join(formas[i:j])
                    if chave not in candidatos:
                        continue
                    s = stats.get(chave)
                    if s is None:
                        s = stats[chave] = [0, 0, 0, ano, set(), collections.Counter()]
                    s[3] = min(s[3], ano)
                    if ano <= ate:
                        s[0] += 1
                        continue
                    s[4].add(site)
                    s[5][ano] += 1
                    if tem_caixa:
                        s[1] += 1
                        if all(p[0].isupper() for p in palavras[i:j] if eh_conteudo(p.lower())):
                            s[2] += 1
        return stats, total_exclusao
