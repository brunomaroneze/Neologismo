"""Traz as 620 palavras marcadas como "não é neologismo" no neologism_detector.

São as rejeições feitas na versão anterior, mais as palavras que ela já
tinha conferido no Dicio.com.br. Entram na lista geral com a origem "legado",
para a equipe poder revê-las no painel.
"""

from pathlib import Path

from django.db import migrations

ARQUIVO = Path(__file__).resolve().parents[1] / 'dados' / 'ignoradas_legado.txt'


def importar(apps, schema_editor):
    PalavraIgnorada = apps.get_model('detector', 'PalavraIgnorada')
    palavras = {
        linha.strip().lower()
        for linha in ARQUIVO.read_text(encoding='utf-8').splitlines()
        if linha.strip()
    }
    PalavraIgnorada.objects.bulk_create(
        [PalavraIgnorada(palavra=p[:100], origem='legado') for p in sorted(palavras)],
        ignore_conflicts=True,
    )


def remover(apps, schema_editor):
    PalavraIgnorada = apps.get_model('detector', 'PalavraIgnorada')
    PalavraIgnorada.objects.filter(origem='legado').delete()


class Migration(migrations.Migration):
    dependencies = [
        ('detector', '0002_descartes_e_analises'),
    ]

    operations = [
        migrations.RunPython(importar, remover),
    ]
