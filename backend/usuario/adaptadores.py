"""Adaptadores do allauth: no lançamento restrito (config/restrito.py), o
cadastro fica fechado, inclusive pelo login social. As contas da equipe são
criadas pelos administradores."""

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings


class ContaAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return not settings.SITE_RESTRITO


class ContaSocialAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return not settings.SITE_RESTRITO
