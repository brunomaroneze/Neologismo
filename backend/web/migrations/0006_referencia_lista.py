"""Separa as indicações de leitura em duas listas e tira Saussure da bibliografia.

Tudo o que já estava no banco de referências fica na "Bibliografia sobre
Neologia" (o padrão do campo novo). A outra lista, "Publicações do
Neoscópio", começa vazia e é preenchida pelo painel.
"""

from django.db import migrations, models


def remover_saussure(apps, schema_editor):
    # Entrou pela 0005 (referências iniciais) e não é obra sobre neologia.
    Referencia = apps.get_model('web', 'Referencia')
    Referencia.objects.filter(
        autoria__istartswith='SAUSSURE', titulo__iexact='Curso de linguística geral',
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0005_referencias_iniciais'),
    ]

    operations = [
        migrations.AddField(
            model_name='referencia',
            name='lista',
            field=models.CharField(
                choices=[
                    ('publicacoes', 'Publicações do Neoscópio'),
                    ('bibliografia', 'Bibliografia sobre Neologia'),
                ],
                db_index=True,
                default='bibliografia',
                help_text='Publicações do Neoscópio: textos da equipe sobre o projeto. '
                          'Bibliografia sobre Neologia: obras de referência.',
                max_length=12,
            ),
        ),
        # Sem volta: a obra removida pode ser cadastrada de novo pelo painel.
        migrations.RunPython(remover_saussure, migrations.RunPython.noop),
    ]
