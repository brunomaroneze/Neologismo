"""Gera os pacotes derivados de uma fonte a partir do córpus limpo.

    python manage.py derivar_corpus VEJA [--licenca TEXTO] [--origem LIMPO] [--destino DERIVADOS]

Lê LIMPO/<FONTE>/<ano>.txt e grava DERIVADOS/<FONTE>/<ano>/ (ver
detector/derivados.py). É o passo que precisa rodar antes de apagar os
textos de fontes que não autorizam o armazenamento (Veja, Terra). O texto
limpo não é apagado aqui: confira os pacotes e apague à parte.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.corpus import LIMPO, arquivos, linhas
from detector.derivados import DERIVADOS, Derivador, ler_ime


class Command(BaseCommand):
    help = 'Gera os pacotes derivados (contagens, n-gramas, contextos, coocorrências) de uma fonte.'

    def add_arguments(self, parser):
        parser.add_argument('fonte', help='Nome da pasta da fonte no córpus limpo (ex.: VEJA).')
        parser.add_argument('--licenca', default='',
                            help='Termos de uso da fonte, para o meta.json.')
        parser.add_argument('--origem', default=str(LIMPO))
        parser.add_argument('--destino', default=str(DERIVADOS))

    def handle(self, *args, fonte, licenca, origem, destino, **options):
        lista = [item for item in arquivos(origem) if item[0] == fonte]
        if not lista:
            raise CommandError(f'Nenhum arquivo de {fonte} em {origem}.')
        dicionario = ler_ime()
        for _fonte, ano, caminho in lista:
            derivador = Derivador(fonte, ano, dicionario, licenca=licenca)
            for linha in linhas(caminho):
                if linha.strip():
                    derivador.adicionar(linha.strip())
            meta = derivador.gravar(Path(destino))
            self.stdout.write(
                f'{fonte} {ano}: {meta["palavras"]} palavras, {meta["formas"]} formas, '
                f'{len(derivador.contextos)} contextos'
            )
        self.stdout.write(self.style.SUCCESS(f'Pacotes em {Path(destino) / fonte}'))
