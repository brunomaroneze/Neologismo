"""Coleta matérias das fontes autorizadas (ver detector/coleta.py).

    python manage.py coletar [FONTE ...] [--desde 2022-01-01] [--ate AAAA-MM-DD]
                             [--continuo] [--intervalo 6]

Sem --desde, cada fonte continua de onde parou (data da última matéria
guardada) ou começa em 2022-01-01. Com --continuo, repete a coleta a cada
--intervalo horas: é o modo do serviço "coletor" na VPS.
"""

import datetime
import time

from django.core.management.base import BaseCommand, CommandError

from detector.coleta import COLETA, COLETORES, FONTES, INICIO_PADRAO, Arquivo


class Command(BaseCommand):
    help = 'Coleta matérias das fontes autorizadas para o córpus.'

    def add_arguments(self, parser):
        parser.add_argument('fontes', nargs='*', help=f'Padrão: todas ({", ".join(FONTES)}).')
        parser.add_argument('--desde', type=datetime.date.fromisoformat, default=None)
        parser.add_argument('--ate', type=datetime.date.fromisoformat, default=None)
        parser.add_argument('--destino', default=str(COLETA))
        parser.add_argument('--continuo', action='store_true')
        parser.add_argument('--intervalo', type=float, default=6, help='Horas entre rodadas.')

    def handle(self, *args, fontes, desde, ate, destino, continuo, intervalo, **options):
        fontes = fontes or list(FONTES)
        desconhecidas = set(fontes) - set(FONTES)
        if desconhecidas:
            raise CommandError(f'Fontes desconhecidas: {", ".join(sorted(desconhecidas))}.')
        while True:
            for fonte in fontes:
                self.rodada(fonte, desde, ate, destino)
            if not continuo:
                break
            time.sleep(intervalo * 3600)

    def rodada(self, fonte, desde, ate, destino):
        config = FONTES[fonte]
        if not config['armazenar']:
            self.stderr.write(f'{fonte}: coleta sem armazenamento ainda não implementada.')
            return
        arquivo = Arquivo(fonte, destino)
        inicio = desde or (
            datetime.date.fromisoformat(arquivo.ultima_data[:10]) if arquivo.ultima_data
            else INICIO_PADRAO
        )
        try:
            novas = COLETORES[config['tipo']](
                fonte, config, arquivo, inicio, ate, log=self.stdout.write)
        except Exception as erro:  # uma fonte fora do ar não para as outras
            self.stderr.write(f'{fonte}: erro na coleta ({erro}); segue na próxima rodada.')
            return
        self.stdout.write(self.style.SUCCESS(f'{fonte}: {novas} matérias novas desde {inicio}.'))
