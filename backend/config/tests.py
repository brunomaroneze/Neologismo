import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse


class ConfiguracaoTests(SimpleTestCase):
    """Protege configurações que um merge pode sabotar em silêncio."""

    def test_paginacao_customizada_esta_ativa(self):
        """Regressão: um merge trouxe um segundo DEFAULT_PAGINATION_CLASS para
        dentro de REST_FRAMEWORK. Chave duplicada em dict Python não dá erro —
        a última vence — e a paginação com `page`/`total_pages` era descartada
        sem nenhum aviso."""
        self.assertEqual(
            settings.REST_FRAMEWORK['DEFAULT_PAGINATION_CLASS'],
            'config.pagination.PaginacaoPadrao',
        )

    def test_escopos_de_throttle_declarados(self):
        """Um ScopedRateThrottle com escopo ausente levanta
        ImproperlyConfigured só quando a rota é chamada."""
        taxas = settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']
        for escopo in ('login', 'cadastro', 'envio', 'curtida'):
            self.assertIn(escopo, taxas)

    def _carregar_settings(self, chave):
        """Importa o settings num processo novo: ele é avaliado no import."""
        ambiente = {
            **os.environ,
            'DJANGO_SETTINGS_MODULE': 'config.settings',
            'DEBUG': 'False',
            'SECRET_KEY': chave,
            'ALLOWED_HOSTS': 'neoscopio.exemplo.com',
        }
        return subprocess.run(
            [sys.executable, '-c', 'import django; django.setup()'],
            env=ambiente, cwd=settings.BASE_DIR, capture_output=True, text=True,
        )

    def test_producao_recusa_secret_key_de_exemplo(self):
        for chave in ('chave-de-desenvolvimento-nao-use-em-producao', 'curta'):
            with self.subTest(chave=chave):
                resultado = self._carregar_settings(chave)
                self.assertNotEqual(resultado.returncode, 0)
                self.assertIn('SECRET_KEY fraca', resultado.stderr)

    def test_producao_aceita_secret_key_forte(self):
        resultado = self._carregar_settings('k8Jd2-' * 12)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)

    def test_lancamento_restrito_ligado_por_padrao(self):
        """Um .env sem SITE_RESTRITO não pode abrir o site ao público."""
        ambiente = {k: v for k, v in os.environ.items() if k != 'SITE_RESTRITO'}
        resultado = subprocess.run(
            [sys.executable, '-c',
             'import django; django.setup(); from django.conf import settings; '
             + 'print(settings.SITE_RESTRITO)'],
            env={**ambiente, 'DJANGO_SETTINGS_MODULE': 'config.settings', 'DEBUG': 'True',
                 'SECRET_KEY': 'teste'},
            cwd=settings.BASE_DIR, capture_output=True, text=True,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(resultado.stdout.strip(), 'True')


@override_settings(VERSAO='1.0.0', COMMIT='abc1234', DOI='')
class VersaoTests(TestCase):
    """Versão e DOI no rodapé e no health (docs/VERSIONAMENTO.md)."""

    def test_versao_oficial_no_rodape(self):
        resposta = self.client.get(reverse('web:sobre'))
        self.assertContains(resposta, 'Versão 1.0.0')
        self.assertNotContains(resposta, 'desenvolvimento')
        self.assertNotContains(resposta, 'DOI')

    @override_settings(VERSAO='develop')
    def test_branch_aparece_como_desenvolvimento(self):
        resposta = self.client.get(reverse('web:sobre'))
        self.assertContains(resposta, 'Versão de desenvolvimento (develop · abc1234)')

    @override_settings(DOI='10.5281/zenodo.123')
    def test_doi_vira_link(self):
        resposta = self.client.get(reverse('web:sobre'))
        self.assertContains(resposta, 'href="https://doi.org/10.5281/zenodo.123"')

    def test_health_informa_versao(self):
        dados = self.client.get('/api/health/').json()
        self.assertEqual(dados['versao'], '1.0.0')
        self.assertEqual(dados['commit'], 'abc1234')
