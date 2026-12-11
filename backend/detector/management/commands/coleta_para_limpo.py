"""Converte as matérias coletadas para o formato do córpus limpo.

    python manage.py coleta_para_limpo [FONTE ...] [--origem COLETA] [--destino LIMPO]

Lê COLETA/<FONTE>/*.jsonl e grava LIMPO/<FONTE>/<ano>.txt (um parágrafo por
linha), com a mesma normalização e remoção de frases repetidas do
limpar_corpus. Depois disso, derivar_corpus, expressoes_recentes e
mudanca_semantica leem a fonte como as demais.
"""

import collections
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from detector.coleta import COLETA
from detector.corpus import LIMPO
from detector.management.commands.limpar_corpus import Deduplicador, normalizar


class Command(BaseCommand):
    help = 'Converte as matérias coletadas (JSONL) para o córpus limpo (um arquivo por ano).'

    def add_arguments(self, parser):
        parser.add_argument('fontes', nargs='*', help='Padrão: todas as pastas da coleta.')
        parser.add_argument('--origem', default=str(COLETA))
        parser.add_argument('--destino', default=str(LIMPO))

    def handle(self, *args, fontes, origem, destino, **options):
        origem, destino = Path(origem), Path(destino)
        fontes = fontes or sorted(p.name for p in origem.iterdir() if p.is_dir())
        if not fontes:
            raise CommandError(f'Nenhuma fonte em {origem}.')
        for fonte in fontes:
            materias = []
            for caminho in sorted((origem / fonte).glob('*.jsonl')):
                with open(caminho, encoding='utf-8') as f:
                    materias.extend(json.loads(linha) for linha in f)
            materias.sort(key=lambda m: m['data'])
            dedup = Deduplicador()
            por_ano = collections.defaultdict(list)
            for materia in materias:
                for bruto in [materia['titulo'], *materia['texto'].split('\n')]:
                    paragrafo = dedup.filtrar(normalizar(bruto))
                    if paragrafo:
                        por_ano[int(materia['data'][:4])].append(paragrafo)
            (destino / fonte).mkdir(parents=True, exist_ok=True)
            for ano, paragrafos in sorted(por_ano.items()):
                with open(destino / fonte / f'{ano}.txt', 'w', encoding='utf-8',
                          newline='\n') as f:
                    f.write('\n'.join(paragrafos) + '\n')
            self.stdout.write(
                f'{fonte}: {len(materias)} matérias, anos {sorted(por_ano)}, '
                f'{dedup.repetidas} frases repetidas removidas'
            )
