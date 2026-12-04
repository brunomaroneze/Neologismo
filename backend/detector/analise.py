"""Detecção de candidatos a neologismo num texto (método: docs/metodo-extrator.md).

1. spaCy (pt_core_news_sm) separa palavras, frases, classe gramatical e
   entidades; só substantivos, adjetivos e verbos viram candidatos, e nomes
   próprios ficam de fora. Antes, palavras coladas por quebra de parágrafo
   perdida ("abrilDa", "calorAngiologista") são separadas na maiúscula
   interna.
2. Cada palavra é procurada no corpus de exclusão (PalavraLexico: lista do
   IME-USP + palavras com MIN_OCORRENCIAS_CORPUS ou mais ocorrências nos
   textos jornalísticos de 2007 a 2019), na forma escrita, no lema, sem
   pronome enclítico ("fazê-lo" -> "fazer") e na grafia anterior ao Acordo
   Ortográfico ("ideia" -> "idéia").
3. O que não está lá nem foi marcado como "não é neologismo" é candidato. A
   marcação da equipe (PalavraIgnorada) vale para todos; a de um usuário
   comum (PalavraDescartada), só para ele.
4. Três informações acompanham o candidato, sem excluí-lo: se já está no
   Neoscópio; se consta no VOLP (a ABL vem incorporando neologismos
   recentes); e se tem atestações raras no corpus de exclusão
   (PalavraAtestada: "atestada N vezes, desde ANO").

Textos longos (arquivos TXT) são analisados em blocos de até MAX_CARACTERES,
cortados em quebra de parágrafo ou fim de frase.

O classificador do processo de formação (classificador.py) está fora do
extrator até ser revisto e avaliado.
"""

import re
import threading
from bisect import bisect_left
from dataclasses import dataclass, field

from django.db.models.functions import Lower

from neologismo.models import Neologismo

from .models import (
    PalavraAtestada,
    PalavraDescartada,
    PalavraIgnorada,
    PalavraLexico,
    PalavraVolp,
)

# Análise na tela; também é o tamanho de cada bloco de um texto longo.
MAX_CARACTERES = 20_000
# Arquivo TXT, analisado em segundo plano.
MAX_CARACTERES_ARQUIVO = 300_000
CLASSES_CANDIDATAS = {'NOUN': 'Substantivo', 'ADJ': 'Adjetivo', 'VERB': 'Verbo'}
ENTIDADES_IGNORADAS = {'PER', 'LOC', 'ORG', 'MISC'}
FINAIS_ENCLITICOS = [
    '-o', '-a', '-os', '-as', '-lo', '-la', '-los', '-las', '-no', '-na', '-nos', '-nas',
    '-se', '-lhe', '-lhes', '-me', '-te',
]
# Derivados de nome próprio ("Bolsonarismo", "Lulista") costumam vir com
# maiúscula e o spaCy os marca como nome de pessoa; com estes sufixos, a
# palavra é analisada mesmo assim. (-iano fica de fora: Mariana, Adriano...)
SUFIXOS_DE_DERIVADOS = ('ismo', 'ismos', 'ista', 'istas', 'ização', 'izações')
HORA = re.compile(r'^\d{1,2}h(\d{2})?(min)?$')
NAO_LETRA = re.compile(r'[^a-záàâãéêíóôõúüç\-]')
# Acentos que o Acordo Ortográfico de 1990 tirou ("idéia" -> "ideia").
ACENTOS_ANTERIORES = [
    ('eia', 'éia'), ('eio', 'éio'), ('oia', 'óia'), ('oio', 'óio'),
    ('oic', 'óic'), ('eic', 'éic'), ('oid', 'óid'), ('oo', 'ôo'), ('eem', 'êem'),
]
# Duas palavras coladas: 3+ minúsculas seguidas de maiúscula + minúscula
# ("abrilDa", "dezembroApesar"). Com menos de 3 à esquerda, é grafia de marca
# ("iPhone", "eSports") e fica como está.
COLAGEM = re.compile(
    r'(?<=[a-záàâãéêíóôõúüç]{3})(?=[A-ZÁÀÂÃÉÊÍÓÔÕÚÜÇ][a-záàâãéêíóôõúüç])'
)

_nlp = None
_trava_nlp = threading.Lock()


def limpar_texto(texto):
    """Texto de entrada sem caracteres nulos e sem espaços nas pontas.

    O Postgres não guarda o caractere nulo em campos de texto (a sessão e a
    fila de arquivos ficam no banco). Vale para o site e para a API.
    """
    return texto.replace('\x00', '').strip()


def carregar_nlp():
    """Modelo do spaCy, carregado uma vez por processo e só quando usado."""
    global _nlp
    with _trava_nlp:
        if _nlp is None:
            import spacy
            _nlp = spacy.load('pt_core_news_sm')
            _nlp.max_length = MAX_CARACTERES * 2
    return _nlp


def e_derivado_de_nome(palavra):
    return any(
        palavra.endswith(sufixo) and len(palavra) >= len(sufixo) + 4
        for sufixo in SUFIXOS_DE_DERIVADOS
    )


def formas_para_conferir(palavra, lema):
    """Formas a procurar no léxico: a escrita, o lema e sem pronome enclítico."""
    formas = {palavra, lema}
    if ' ' in lema:
        formas.add(lema.split(' ')[0])
    for final in FINAIS_ENCLITICOS:
        if palavra.endswith(final) and len(palavra) > len(final) + 1:
            base = palavra[: -len(final)]
            formas.add(base)
            for acentuada, infinitivo in (('á', 'ar'), ('ê', 'er'), ('i', 'ir'), ('ô', 'or')):
                if base.endswith(acentuada):
                    formas.add(base[:-1] + infinitivo)
    for forma in list(formas):
        formas |= grafias_anteriores(forma)
    # O léxico ainda tem grafias com trema ("lingüista"): a importação guarda
    # também a forma sem trema, e aqui procuramos sempre sem ele.
    return {f.replace('ü', 'u') for f in formas if f}


def grafias_anteriores(forma):
    """Como a palavra se escrevia antes do Acordo Ortográfico de 1990.

    O léxico é anterior ao Acordo: tem "idéia", "vôo" e "antiinflamatório",
    mas não "ideia", "voo" e "anti-inflamatório", que sem isto apareceriam
    como candidatos. (O trema já é tratado na importação do léxico.)
    """
    variantes = {forma}
    for atual, antiga in ACENTOS_ANTERIORES:
        if atual in forma:
            variantes |= {v.replace(atual, antiga) for v in variantes}
    if '-' in forma:
        variantes |= {v.replace('-', '') for v in variantes}
    return variantes - {forma}


@dataclass
class Candidato:
    palavra: str
    lema: str
    classe: str
    frase: str
    frases: list = field(default_factory=list)
    ocorrencias: int = 1
    registrado: Neologismo | None = None
    no_volp: bool = False
    atestacao: PalavraAtestada | None = None
    formas: set = field(default_factory=set, repr=False)


@dataclass
class Resultado:
    candidatos: list = field(default_factory=list)
    trechos: list = field(default_factory=list)  # (texto, chave do candidato ou None)
    total_palavras: int = 0

    @property
    def novos(self):
        return [c for c in self.candidatos if not c.registrado]


def blocos(texto, tamanho=MAX_CARACTERES):
    """Corta o texto em pedaços de até `tamanho`, sem partir frases ao meio.

    Prefere a última quebra de linha do pedaço, depois o último fim de frase,
    depois o último espaço. Juntos, os pedaços refazem o texto exato.
    """
    while len(texto) > tamanho:
        corte = texto.rfind('\n', 0, tamanho) + 1
        if corte < tamanho // 2:
            corte = max(texto.rfind(sinal, 0, tamanho) for sinal in ('. ', '! ', '? ')) + 2
        if corte < tamanho // 2:
            corte = texto.rfind(' ', 0, tamanho) + 1
        if corte <= 0:
            corte = tamanho
        yield texto[:corte]
        texto = texto[corte:]
    if texto:
        yield texto


def separar_coladas(texto):
    """Põe um espaço entre palavras coladas; devolve o texto e onde inseriu.

    As posições são as do texto novo, em ordem, para converter de volta as
    posições dos tokens para o texto original (ver `_no_original`).
    """
    pontos = [m.start() for m in COLAGEM.finditer(texto)]
    if not pontos:
        return texto, []
    partes = []
    anterior = 0
    for ponto in pontos:
        partes.append(texto[anterior:ponto])
        anterior = ponto
    partes.append(texto[anterior:])
    inseridos = [ponto + numero for numero, ponto in enumerate(pontos)]
    return ' '.join(partes), inseridos


def _no_original(posicao, inseridos):
    return posicao - bisect_left(inseridos, posicao)


def _possiveis(doc):
    """Tokens que podem ser neologismos e o total de palavras do documento."""
    possiveis = []
    total = 0
    for token in doc:
        if token.is_space or token.is_punct or token.like_num or token.like_url or token.like_email:
            continue
        palavra = NAO_LETRA.sub('', token.text.lower()).strip('-')
        if not palavra or HORA.match(token.text.lower()):
            continue
        total += 1
        derivado = e_derivado_de_nome(palavra)
        if len(palavra) < 3 or not derivado and (
            token.pos_ not in CLASSES_CANDIDATAS
            or token.ent_type_ in ENTIDADES_IGNORADAS
            # maiúscula no meio da frase: nome próprio que o spaCy não marcou
            or token.text[:1].isupper() and token.i != token.sent.start
        ):
            continue
        lema = NAO_LETRA.sub('', token.lemma_.lower())
        possiveis.append((token, palavra, lema, formas_para_conferir(palavra, lema)))
    return possiveis, total


def palavras_conhecidas(formas, usuario=None):
    """Das `formas`, as que estão no léxico ou foram descartadas.

    As descartadas pela equipe valem para todos; as de um usuário, só para ele.
    """
    if not formas:
        return set()
    conhecidas = set()
    for modelo in (PalavraLexico, PalavraIgnorada):
        conhecidas |= set(
            modelo.objects.filter(palavra__in=formas).values_list('palavra', flat=True)
        )
    if usuario is not None and usuario.is_authenticated:
        conhecidas |= set(
            PalavraDescartada.objects.filter(usuario=usuario, palavra__in=formas)
            .values_list('palavra', flat=True)
        )
    return conhecidas


def analisar(texto, usuario=None, limite=MAX_CARACTERES, com_trechos=True):
    """Candidatos a neologismo do texto (até `limite` caracteres).

    `com_trechos=False` dispensa o texto marcado, que só serve para a tela.
    """
    texto = texto[:limite]
    nlp = carregar_nlp()
    candidatos = {}
    trechos = []
    total = 0

    for bloco in blocos(texto):
        processado, inseridos = separar_coladas(bloco)
        doc = nlp(processado)

        # 1. Filtra os tokens que podem ser neologismos.
        possiveis, palavras_no_bloco = _possiveis(doc)
        total += palavras_no_bloco

        # 2. Uma consulta só ao léxico e aos descartes, para o bloco todo.
        conhecidas = palavras_conhecidas(
            set().union(*(formas for *_, formas in possiveis)), usuario,
        )

        # 3. Agrupa os candidatos por palavra, com todas as frases em que aparecem.
        marcados = {}
        for token, palavra, lema, formas in possiveis:
            if formas & conhecidas:
                continue
            marcados[token.i] = palavra
            frase = token.sent.text.strip()
            candidato = candidatos.get(palavra)
            if candidato:
                candidato.ocorrencias += 1
                if frase not in candidato.frases:
                    candidato.frases.append(frase)
                continue
            candidatos[palavra] = Candidato(
                palavra=palavra,
                lema=lema or palavra,
                classe=CLASSES_CANDIDATAS.get(token.pos_, 'Substantivo'),
                frase=frase,
                frases=[frase],
                formas=formas,
            )

        # 4. Texto em trechos, com os candidatos marcados (o template escapa
        # tudo). Os trechos saem do texto original, sem os espaços inseridos
        # entre palavras coladas.
        if com_trechos:
            cursor = 0
            for token in doc:
                inicio = _no_original(token.idx, inseridos)
                fim = _no_original(token.idx + len(token.text), inseridos)
                if inicio > cursor:
                    trechos.append((bloco[cursor:inicio], None))
                trechos.append((bloco[inicio:fim], marcados.get(token.i)))
                cursor = fim
            if cursor < len(bloco):
                trechos.append((bloco[cursor:], None))

    # Os que já estão no banco aparecem com o link para o verbete.
    lista = list(candidatos.values())
    chaves = {c.palavra for c in lista} | {c.lema for c in lista}
    registrados = {}
    if chaves:
        for neologismo in Neologismo.objects.annotate(
            titulo_min=Lower('titulo'),
        ).filter(titulo_min__in=chaves):
            registrados.setdefault(neologismo.titulo_min, neologismo)

    # O VOLP e as atestações raras no corpus de exclusão só informam (passo 4).
    formas = set().union(*(c.formas for c in lista)) if lista else set()
    no_volp = set()
    atestadas = {}
    if formas:
        no_volp = set(
            PalavraVolp.objects.filter(palavra__in=formas).values_list('palavra', flat=True)
        )
        atestadas = {a.palavra: a for a in PalavraAtestada.objects.filter(palavra__in=formas)}

    for candidato in lista:
        candidato.registrado = registrados.get(candidato.palavra) or registrados.get(candidato.lema)
        candidato.no_volp = bool(candidato.formas & no_volp)
        candidato.atestacao = _atestacao(candidato, atestadas)

    # Primeiro os que não aparecem em lugar nenhum; depois os atestados no
    # corpus de exclusão; depois os do VOLP; por último os já no Neoscópio.
    lista.sort(key=lambda c: (
        c.registrado is not None, c.atestacao is not None, c.no_volp, -c.ocorrencias, c.palavra,
    ))
    return Resultado(candidatos=lista, trechos=_juntar(trechos), total_palavras=total)


def _atestacao(candidato, atestadas):
    """A atestação do corpus de exclusão para o candidato (forma, depois lema)."""
    for forma in (candidato.palavra, candidato.lema, *sorted(candidato.formas)):
        if forma in atestadas:
            return atestadas[forma]
    return None


def _juntar(trechos):
    """Junta trechos de texto comum vizinhos (menos elementos no HTML)."""
    juntos = []
    for texto, chave in trechos:
        if chave is None and juntos and juntos[-1][1] is None:
            juntos[-1] = (juntos[-1][0] + texto, None)
        else:
            juntos.append((texto, chave))
    return juntos
