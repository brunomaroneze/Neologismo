"""Atende um pedido de exclusão de conta (LGPD, art. 18) sem apagar verbetes.

    python manage.py anonimizar_usuario fulano
    python manage.py anonimizar_usuario fulano --sim   # sem pedir confirmação

Os neologismos que a pessoa enviou pertencem ao projeto e não podem ser
apagados junto com a conta (Neologismo.autor é PROTECT). Por isso a conta
não é apagada: perde tudo o que identifica a pessoa e é desativada.

- Some: nome de usuário (vira "anonimo-<id>"), nome, e-mail, senha, e-mails
  confirmados, logins sociais, tokens da API, comentários do blog, curtidas,
  fichas pessoais e análises do extrator.
- Fica: os neologismos enviados (sem vínculo com a pessoa) e os descartes do
  extrator, que só são usados de forma agregada.
"""

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.authtoken.models import Token


def anonimizar(usuario):
    """Remove os dados pessoais da conta e a desativa. Devolve o novo nome."""
    usuario.comentarios_blog.all().delete()
    usuario.posts_curtidos.clear()
    usuario.neologismos_curtidos.clear()
    usuario.neologismos_rejeitados.clear()
    usuario.fichas.all().delete()
    usuario.analises_arquivo.all().delete()
    EmailAddress.objects.filter(user=usuario).delete()
    SocialAccount.objects.filter(user=usuario).delete()
    Token.objects.filter(user=usuario).delete()

    usuario.username = f'anonimo-{usuario.pk}'
    usuario.first_name = ''
    usuario.last_name = ''
    usuario.email = ''
    usuario.is_active = False
    usuario.is_staff = False
    usuario.is_admin = False
    usuario.is_superuser = False
    usuario.set_unusable_password()
    usuario.save()
    return usuario.username


class Command(BaseCommand):
    help = 'Anonimiza e desativa uma conta, mantendo no banco os neologismos que ela enviou.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--sim', action='store_true', help='Não pede confirmação.')

    def handle(self, *args, username, sim, **options):
        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(username=username)
        except Usuario.DoesNotExist:
            raise CommandError(f'Usuário "{username}" não encontrado.') from None

        verbetes = usuario.meus_neologismos.count()
        self.stdout.write(
            f'{username} ({usuario.email or "sem e-mail"}): '
            f'{verbetes} neologismo(s) ficam no banco; nome, e-mail, comentários, '
            'curtidas, fichas e análises serão apagados.'
        )
        if not sim and input('Confirmar? Digite "sim": ').strip().lower() != 'sim':
            raise CommandError('Cancelado.')

        with transaction.atomic():
            novo = anonimizar(usuario)
        self.stdout.write(self.style.SUCCESS(f'Conta anonimizada e desativada: agora é "{novo}".'))
