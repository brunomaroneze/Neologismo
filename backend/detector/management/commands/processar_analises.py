"""Processa a fila de arquivos TXT enviados ao extrator.

    python manage.py processar_analises            # fica rodando (serviço worker)
    python manage.py processar_analises --uma-vez  # esvazia a fila e sai

Em produção roda no serviço `worker` do docker-compose.prod.yml.
"""

import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from detector import fila

# A cada quantas voltas (de INTERVALO segundos) apaga as análises vencidas.
VOLTAS_ENTRE_LIMPEZAS = 720


class Command(BaseCommand):
    help = 'Processa os arquivos TXT enviados ao extrator de neologismos.'

    def add_arguments(self, parser):
        parser.add_argument('--uma-vez', action='store_true',
                            help='Processa o que estiver na fila e sai.')
        parser.add_argument('--intervalo', type=float, default=5,
                            help='Segundos entre as consultas à fila (padrão: 5).')

    def handle(self, *args, uma_vez=False, intervalo=5, **options):
        reabertas = fila.reabrir_interrompidas()
        if reabertas:
            self.stdout.write(f'{reabertas} análise(s) interrompida(s) voltaram para a fila.')

        if uma_vez:
            feitas = fila.processar_fila()
            self.stdout.write(self.style.SUCCESS(f'{feitas} análise(s) processada(s).'))
            return

        # `docker stop` manda SIGTERM: termina a análise em curso e sai.
        self._parar = False
        signal.signal(signal.SIGTERM, self._pedir_parada)

        self.stdout.write('Aguardando arquivos para analisar...')
        voltas = 0
        while not self._parar:
            close_old_connections()
            if voltas % VOLTAS_ENTRE_LIMPEZAS == 0:
                fila.apagar_vencidas()
            analise = fila.pegar_proxima()
            if analise is None:
                time.sleep(intervalo)
                voltas += 1
                continue
            fila.processar(analise)
            self.stdout.write(
                f'Análise {analise.pk} ({analise.nome_arquivo}): {analise.get_situacao_display()}.'
            )

    def _pedir_parada(self, *_):
        self._parar = True
