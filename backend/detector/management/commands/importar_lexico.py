"""Carrega as listas de palavras do detector:

- o léxico (≈480 mil formas, detector/dados/lexico.txt.gz), que filtra: o que
  está nele não é candidato;
- o VOLP da ABL (≈315 mil lemas e gentílicos, detector/dados/volp.txt.gz),
  que só informa: o candidato aparece com a indicação "consta no VOLP".

    python manage.py importar_lexico            # recarrega tudo
    python manage.py importar_lexico --se-vazio # só acrescenta o que faltar

O entrypoint do container roda a versão --se-vazio a cada start: no primeiro
deploy carrega tudo; quando uma lista nova entra, acrescenta só o que falta;
nos demais, não faz nada.
"""

import gzip
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from detector.models import PalavraLexico, PalavraVolp

DADOS = Path(__file__).resolve().parents[2] / 'dados'
LISTAS = [
    (PalavraLexico, DADOS / 'lexico.txt.gz', 'Léxico'),
    (PalavraVolp, DADOS / 'volp.txt.gz', 'VOLP'),
]
LOTE = 5000


def ler_lista(caminho):
    with gzip.open(caminho, 'rt', encoding='utf-8') as arquivo:
        palavras = {linha.strip() for linha in arquivo if linha.strip()}
    # Grafias anteriores ao Acordo Ortográfico ("lingüista") valem também
    # sem o trema, que é como o detector procura.
    palavras |= {p.replace('ü', 'u') for p in palavras if 'ü' in p}
    return sorted(p for p in palavras if len(p) <= 100)


def _inserir(modelo, palavras):
    for inicio in range(0, len(palavras), LOTE):
        modelo.objects.bulk_create(
            [modelo(palavra=p) for p in palavras[inicio:inicio + LOTE]],
            ignore_conflicts=True,
        )


class Command(BaseCommand):
    help = 'Importa o léxico e o VOLP usados pelo detector de neologismos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--se-vazio', action='store_true',
            help='Só acrescenta o que faltar; não faz nada se as listas estiverem completas.',
        )

    def handle(self, *args, se_vazio=False, **options):
        for modelo, caminho, nome in LISTAS:
            palavras = ler_lista(caminho)
            if se_vazio:
                if modelo.objects.count() >= len(palavras):
                    self.stdout.write(f'{nome} já carregado.')
                    continue
                with transaction.atomic():
                    _inserir(modelo, palavras)
                self.stdout.write(
                    self.style.SUCCESS(f'{nome} completado: {len(palavras)} palavras.'),
                )
                continue

            with transaction.atomic():
                modelo.objects.all().delete()
                _inserir(modelo, palavras)
            self.stdout.write(self.style.SUCCESS(f'{nome} carregado: {len(palavras)} palavras.'))
