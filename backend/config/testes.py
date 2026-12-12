"""Executor dos testes: roda com o site aberto (SITE_RESTRITO=False), para
os testes de cada funcionalidade valerem para qualquer usuário. Os testes do
lançamento restrito ligam a chave com override_settings."""

from django.conf import settings
from django.test.runner import DiscoverRunner


class ExecutorDeTestes(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.SITE_RESTRITO = False
