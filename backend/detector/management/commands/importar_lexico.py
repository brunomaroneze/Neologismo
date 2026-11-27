"""Carrega o léxico do detector: a lista original (≈480 mil formas, em
detector/dados/lexico.txt.gz) mais o VOLP da ABL (≈290 mil lemas e
gentílicos, em detector/dados/volp.txt.gz).

    python manage.py importar_lexico            # recarrega tudo
    python manage.py importar_lexico --se-vazio # só acrescenta o que faltar

O entrypoint do container roda a versão --se-vazio a cada start: no primeiro
deploy carrega tudo; quando um arquivo novo entra (como o VOLP), acrescenta
só as palavras que faltam; nos demais, não faz nada.
"""

import gzip
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from detector.models import PalavraLexico

DADOS = Path(__file__).resolve().parents[2] / 'dados'
ARQUIVOS = [DADOS / 'lexico.txt.gz', DADOS / 'volp.txt.gz']
LOTE = 5000


def palavras_do_lexico():
    palavras = set()
    for caminho in ARQUIVOS:
        with gzip.open(caminho, 'rt', encoding='utf-8') as arquivo:
            palavras |= {linha.strip() for linha in arquivo if linha.strip()}
    # Grafias anteriores ao Acordo Ortográfico ("lingüista") valem também
    # sem o trema, que é como o detector procura.
    palavras |= {p.replace('ü', 'u') for p in palavras if 'ü' in p}
    return sorted(p for p in palavras if len(p) <= 100)


def _inserir(palavras):
    for inicio in range(0, len(palavras), LOTE):
        PalavraLexico.objects.bulk_create(
            [PalavraLexico(palavra=p) for p in palavras[inicio:inicio + LOTE]],
            ignore_conflicts=True,
        )


class Command(BaseCommand):
    help = 'Importa o léxico usado pelo detector de neologismos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--se-vazio', action='store_true',
            help='Só acrescenta o que faltar; não faz nada se o léxico estiver completo.',
        )

    def handle(self, *args, se_vazio=False, **options):
        palavras = palavras_do_lexico()

        if se_vazio:
            if PalavraLexico.objects.count() >= len(palavras):
                self.stdout.write('Léxico já carregado.')
                return
            with transaction.atomic():
                _inserir(palavras)
            self.stdout.write(self.style.SUCCESS(f'Léxico completado: {len(palavras)} palavras.'))
            return

        with transaction.atomic():
            PalavraLexico.objects.all().delete()
            _inserir(palavras)
        self.stdout.write(self.style.SUCCESS(f'Léxico carregado: {len(palavras)} palavras.'))
