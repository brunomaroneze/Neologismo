"""Leitura do córpus limpo (saída do limpar_corpus) e tokenização comum.

O córpus limpo tem um arquivo por site e ano: LIMPO/<SITE>/<ano>.txt, um
parágrafo por linha. Os comandos que o leem escolhem os anos: o córpus de
exclusão é "até ANO_CORTE" e o de estudo é "depois de ANO_CORTE".
"""

import re
from pathlib import Path

LIMPO = Path(__file__).resolve().parents[1] / 'neologismo' / 'data' / 'corpus' / 'limpo'
RESULTADOS = LIMPO.parent / 'resultados'
ANO_CORTE = 2019

LETRA = 'A-Za-zÁÀÂÃÉÊÍÓÔÕÚÜÇáàâãéêíóôõúüç'
TOKEN = re.compile(rf'[{LETRA}]+(?:-[{LETRA}]+)*')
# Palavra ou qualquer outro sinal: o sinal (número, pontuação) separa trechos.
TOKEN_OU_SINAL = re.compile(rf'[{LETRA}]+(?:-[{LETRA}]+)*|[^\s{LETRA}]+')

# Palavras gramaticais: não começam nem terminam uma expressão multipalavra.
GRAMATICAIS = frozenset('''
a à às ao aos o os as um uma uns umas de da do das dos em na no nas nos num numa
dum duma pela pelo pelas pelos por para pra pro com sem sob sobre entre até após
ante contra desde perante e ou mas nem que se porque pois porém como quando onde
enquanto embora conforme não sim já ainda também só apenas mais menos muito
muita muitos muitas pouco pouca poucos poucas tão tanto tanta tantos tantas bem
mesmo mesma mesmos mesmas outro outra outros outras todo toda todos todas cada
qualquer quaisquer algum alguma alguns algumas nenhum nenhuma este esta estes estas
esse essa esses essas aquele aquela aqueles aquelas isto isso aquilo neste nesta
nestes nestas nesse nessa nesses nessas naquele naquela naqueles naquelas deste desta
destes destas desse dessa desses dessas daquele daquela daqueles daquelas eu tu ele
ela nós vós eles elas me te lhe lhes nos vos se si mim ti comigo contigo consigo meu
minha meus minhas teu tua teus tuas seu sua seus suas nosso nossa nossos nossas dele
dela deles delas qual quais quem cujo cuja cujos cujas quanto quanta quantos quantas
é são era eram foi foram ser sido sendo será serão seria seriam seja sejam fosse
está estão estava estavam esteve estar tem têm tinha tinham teve tiveram ter
tido há havia houve haver vai vão ia iam ir faz fazer pode podem poderia
deve devem disse diz afirmou lá aqui aí ali cá então assim agora hoje ontem
sr sra
'''.split())
# Palavras gramaticais que podem ligar as duas pontas de um trigrama
# ("fim de semana", "pé de meia").
LIGACAO = frozenset('de da do das dos e em com sem a à'.split())


def arquivos(origem=LIMPO, ate=None, desde=None):
    """[(site, ano, caminho)] do córpus limpo, em ordem de site e ano."""
    lista = []
    for pasta in sorted(p for p in Path(origem).iterdir() if p.is_dir()):
        for caminho in sorted(pasta.glob('*.txt')):
            if not caminho.stem.isdigit():
                continue
            ano = int(caminho.stem)
            if (ate is None or ano <= ate) and (desde is None or ano >= desde):
                lista.append((pasta.name, ano, caminho))
    return lista


def linhas(caminho):
    with open(caminho, encoding='utf-8') as f:
        yield from f


def trechos(paragrafo):
    """Sequências de palavras sem pontuação nem números no meio.

    Cada trecho é uma lista de palavras com a caixa original; um n-grama
    nunca atravessa vírgula, ponto, aspas ou número.
    """
    atual = []
    for achado in TOKEN_OU_SINAL.finditer(paragrafo):
        texto = achado.group()
        if texto[0].isalpha():
            atual.append(texto)
        elif atual:
            yield atual
            atual = []
    if atual:
        yield atual


def eh_conteudo(forma):
    return len(forma) > 1 and forma not in GRAMATICAIS


def ngramas(formas):
    """Bigramas e trigramas candidatos a expressão multipalavra.

    Devolve (início, fim) sobre a lista de formas em minúsculas. As pontas são
    palavras de conteúdo; o meio de um trigrama é de conteúdo ou de ligação.
    """
    n = len(formas)
    for i in range(n - 1):
        if not eh_conteudo(formas[i]):
            continue
        if eh_conteudo(formas[i + 1]):
            yield i, i + 2
        if i + 2 < n and eh_conteudo(formas[i + 2]) and (
            eh_conteudo(formas[i + 1]) or formas[i + 1] in LIGACAO
        ):
            yield i, i + 3
