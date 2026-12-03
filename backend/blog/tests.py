import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import imagens
from .html import limpar, resumo
from .models import Comentario, Post

Usuario = get_user_model()
SENHA = 'SenhaBemForte123'
TEXTO = '<p>Um texto longo o bastante sobre composição de bases presas.</p>'


class LimpezaTests(SimpleTestCase):
    def test_remove_o_que_executa_codigo(self):
        sujo = (
            '<p onclick="alert(1)">oi</p><script>alert(1)</script>'
            '<a href="javascript:alert(1)">x</a><iframe src="https://x"></iframe>'
            '<img src="x" onerror="alert(1)"><p style="color:red">cor</p>'
        )
        limpo = limpar(sujo)
        for proibido in ('onclick', '<script', 'javascript:', '<iframe', 'onerror', 'style='):
            self.assertNotIn(proibido, limpo)
        self.assertIn('<p>oi</p>', limpo)

    def test_mantem_a_formatacao_do_editor(self):
        limpo = limpar(
            '<h2>Título</h2><p><strong>n</strong> <em>i</em></p><ul><li>a</li></ul>'
            '<blockquote>c</blockquote><a href="https://exemplo.com">link</a>'
        )
        for tag in ('<h2>', '<strong>', '<em>', '<ul>', '<blockquote>'):
            self.assertIn(tag, limpo)
        self.assertIn('rel="noopener noreferrer nofollow"', limpo)

    def test_imagem_so_do_proprio_blog(self):
        self.assertIn('src="/media/blog/2026/12/a.jpg"', limpar('<img src="/media/blog/2026/12/a.jpg" alt="a">'))
        self.assertNotIn('src=', limpar('<img src="https://rastreador.com/pixel.gif">'))
        self.assertNotIn('src=', limpar('<img src="/media/equipe/foto.jpg">'))

    def test_resumo_separa_paragrafos(self):
        self.assertEqual(resumo('<p>fim</p><p>começo &amp; meio</p>'), 'fim começo & meio')
        self.assertEqual(resumo('<p><strong>robô-táxi</strong>, <em>drone</em>.</p>'), 'robô-táxi, drone.')


class BaseBlog(TestCase):
    def setUp(self):
        cache.clear()
        self.comum = Usuario.objects.create_user('leitora', password=SENHA)
        self.pesquisadora = Usuario.objects.create_user(
            'pesquisadora', password=SENHA, is_staff=True, first_name='Ana', last_name='Lima',
        )
        self.professor = Usuario.objects.create_user('professor', password=SENHA, is_admin=True)

    def criar(self, titulo='Bases presas', autor=None, situacao=Post.PUBLICADO, conteudo=TEXTO):
        return Post.objects.create(
            titulo=titulo, autor=autor or self.pesquisadora, situacao=situacao, conteudo=conteudo,
        )

    def entrar(self, usuario):
        self.client.login(username=usuario.username, password=SENHA)


class PaginasPublicasTests(BaseBlog):
    def test_feed_mostra_so_publicados_com_autor_e_resumo(self):
        self.criar('Publicado')
        self.criar('Escondido', situacao=Post.RASCUNHO)

        resposta = self.client.get(reverse('blog:lista'))

        self.assertContains(resposta, 'Publicado')
        self.assertNotContains(resposta, 'Escondido')
        self.assertContains(resposta, 'Ana Lima')
        self.assertContains(resposta, 'Saiba mais')
        self.assertContains(resposta, 'composição de bases presas')

    def test_rascunho_so_para_quem_pode_editar(self):
        rascunho = self.criar(situacao=Post.RASCUNHO)
        url = rascunho.get_absolute_url()

        self.assertEqual(self.client.get(url).status_code, 404)
        self.entrar(self.comum)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.entrar(self.pesquisadora)
        self.assertContains(self.client.get(url), 'Rascunho.')
        self.entrar(self.professor)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_visualizacao_conta_uma_vez_por_sessao(self):
        post = self.criar()
        self.client.get(post.get_absolute_url())
        self.client.get(post.get_absolute_url())
        post.refresh_from_db()
        self.assertEqual(post.visualizacoes, 1)

    def test_conteudo_e_exibido_como_html(self):
        post = self.criar(conteudo='<h2>Derivação</h2><p>texto suficiente para o post</p>')
        self.assertContains(self.client.get(post.get_absolute_url()), '<h2>Derivação</h2>', html=True)

    def test_menu_e_sitemap(self):
        post = self.criar()
        self.assertContains(self.client.get(reverse('web:inicio')), f'href="{reverse("blog:lista")}"')
        self.assertContains(self.client.get(reverse('web:sitemap')), post.get_absolute_url())


class CurtirComentarTests(BaseBlog):
    def test_curtir_alterna_e_responde_json(self):
        post = self.criar()
        self.entrar(self.comum)
        url = reverse('blog:curtir', args=[post.slug])

        dados = self.client.post(url, HTTP_ACCEPT='application/json').json()
        self.assertEqual(dados, {'curtido': True, 'total': 1})
        dados = self.client.post(url, HTTP_ACCEPT='application/json').json()
        self.assertEqual(dados, {'curtido': False, 'total': 0})

    def test_qualquer_pessoa_curte_sem_conta(self):
        post = self.criar()
        url = reverse('blog:curtir', args=[post.slug])

        dados = self.client.post(url, HTTP_ACCEPT='application/json').json()
        self.assertEqual(dados, {'curtido': True, 'total': 1})
        self.assertIn('neoscopio_visitante', self.client.cookies)
        # O mesmo navegador vê a curtida como sua e pode desfazer.
        self.assertContains(self.client.get(post.get_absolute_url()), 'aria-pressed="true"')
        dados = self.client.post(url, HTTP_ACCEPT='application/json').json()
        self.assertEqual(dados, {'curtido': False, 'total': 0})

    def test_total_soma_contas_e_visitantes(self):
        post = self.criar()
        url = reverse('blog:curtir', args=[post.slug])
        self.client.post(url)
        self.entrar(self.comum)
        self.client.post(url)
        outro = self.client_class()
        outro.post(url)

        self.assertEqual(post.curtidas.count(), 1)
        self.assertEqual(post.curtidas_anonimas.count(), 2)
        self.assertContains(self.client.get(reverse('blog:lista')), '<span data-curtir-total>3</span>', html=True)

    def test_curtir_sem_javascript_volta_para_a_pagina(self):
        post = self.criar()
        resposta = self.client.post(reverse('blog:curtir', args=[post.slug]), {'next': reverse('blog:lista')})
        self.assertRedirects(resposta, reverse('blog:lista'), fetch_redirect_response=False)
        resposta = self.client.post(reverse('blog:curtir', args=[post.slug]), {'next': 'https://malicioso.com'})
        self.assertRedirects(resposta, reverse('blog:lista'), fetch_redirect_response=False)

    def test_nao_curte_rascunho(self):
        rascunho = self.criar(situacao=Post.RASCUNHO)
        self.assertEqual(self.client.post(reverse('blog:curtir', args=[rascunho.slug])).status_code, 404)

    def test_comentar_exige_login(self):
        post = self.criar()
        resposta = self.client.post(reverse('blog:comentar', args=[post.slug]), {'texto': 'oi, tudo bem'})
        self.assertEqual(resposta.status_code, 302)
        self.assertIn(reverse('account_login'), resposta['Location'])
        self.assertFalse(Comentario.objects.exists())

    def test_usuario_comum_comenta_e_apaga_o_proprio(self):
        post = self.criar()
        self.entrar(self.comum)

        self.client.post(reverse('blog:comentar', args=[post.slug]), {'texto': 'Gostei do pipocômetro!'})
        comentario = Comentario.objects.get()
        self.assertEqual(comentario.autor, self.comum)
        self.assertContains(self.client.get(post.get_absolute_url()), 'Gostei do pipocômetro!')

        self.client.post(reverse('blog:comentario_remover', args=[comentario.pk]))
        self.assertFalse(Comentario.objects.exists())

    def test_comentario_alheio_so_a_equipe_apaga(self):
        post = self.criar()
        comentario = Comentario.objects.create(post=post, autor=self.professor, texto='Comentário')
        self.entrar(self.comum)

        resposta = self.client.post(reverse('blog:comentario_remover', args=[comentario.pk]))
        self.assertEqual(resposta.status_code, 403)

        self.entrar(self.pesquisadora)
        self.client.post(reverse('blog:comentario_remover', args=[comentario.pk]))
        self.assertFalse(Comentario.objects.exists())

    def test_nao_comenta_em_rascunho(self):
        rascunho = self.criar(situacao=Post.RASCUNHO)
        self.entrar(self.comum)
        resposta = self.client.post(reverse('blog:comentar', args=[rascunho.slug]), {'texto': 'oi, tudo'})
        self.assertEqual(resposta.status_code, 404)


class PainelTests(BaseBlog):
    def test_usuario_comum_nao_escreve(self):
        self.entrar(self.comum)
        for url in (reverse('blog:painel_posts'), reverse('blog:painel_novo')):
            self.assertEqual(self.client.get(url).status_code, 403)
        resposta = self.client.post(reverse('blog:painel_novo'), {'titulo': 'Invasão', 'conteudo': TEXTO, 'publicar': '1'})
        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(Post.objects.exists())

    def test_pesquisadora_publica_com_html_limpo(self):
        self.entrar(self.pesquisadora)

        resposta = self.client.post(reverse('blog:painel_novo'), {
            'titulo': '  Derivação   parassintética ',
            'conteudo': TEXTO + '<script>alert(1)</script>',
            'publicar': '1',
        })

        post = Post.objects.get()
        self.assertRedirects(resposta, post.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(post.titulo, 'Derivação parassintética')
        self.assertEqual(post.slug, 'derivacao-parassintetica')
        self.assertEqual(post.autor, self.pesquisadora)
        self.assertTrue(post.publicado)
        self.assertIsNotNone(post.publicado_em)
        self.assertNotIn('script', post.conteudo)

    def test_rascunho_nao_aparece_e_depois_publica(self):
        self.entrar(self.pesquisadora)
        self.client.post(reverse('blog:painel_novo'), {'titulo': 'Rascunho', 'conteudo': TEXTO, 'rascunho': '1'})
        post = Post.objects.get()
        self.assertFalse(post.publicado)
        self.assertIsNone(post.publicado_em)

        self.client.post(reverse('blog:painel_editar', args=[post.pk]), {'titulo': 'Rascunho', 'conteudo': TEXTO, 'publicar': '1'})
        post.refresh_from_db()
        self.assertTrue(post.publicado)

    def test_texto_vazio_e_recusado(self):
        self.entrar(self.pesquisadora)
        resposta = self.client.post(reverse('blog:painel_novo'), {'titulo': 'Vazio', 'conteudo': '<p> </p>', 'publicar': '1'})
        self.assertContains(resposta, 'Escreva o texto do post')
        self.assertFalse(Post.objects.exists())

    def test_editor_recebe_o_conteudo_ja_limpo_do_servidor(self):
        self.entrar(self.pesquisadora)

        resposta = self.client.post(reverse('blog:painel_novo'), {
            'titulo': '',
            'conteudo': TEXTO + '<img src="x" onerror="alert(1)"><script>alert(1)</script>',
            'publicar': '1',
        })

        self.assertContains(resposta, 'data-editor-area hidden>' + TEXTO)
        self.assertNotContains(resposta, '<script>alert(1)</script>')
        self.assertNotContains(resposta, 'onerror="alert(1)"')

    def test_slug_repetido_ganha_numero(self):
        self.criar('Mesmo título')
        self.assertEqual(self.criar('Mesmo título').slug, 'mesmo-titulo-2')

    def test_pesquisador_so_edita_o_proprio_e_admin_edita_todos(self):
        do_professor = self.criar('Do professor', autor=self.professor)
        self.entrar(self.pesquisadora)
        self.assertEqual(self.client.get(reverse('blog:painel_editar', args=[do_professor.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('blog:painel_remover', args=[do_professor.pk])).status_code, 403)

        da_pesquisadora = self.criar('Da pesquisadora')
        self.entrar(self.professor)
        self.client.post(reverse('blog:painel_remover', args=[da_pesquisadora.pk]))
        self.assertFalse(Post.objects.filter(pk=da_pesquisadora.pk).exists())

    def test_aba_blog_no_painel(self):
        self.entrar(self.pesquisadora)
        self.assertContains(self.client.get(reverse('web:moderacao')), reverse('blog:painel_posts'))


class ImagemTests(BaseBlog):
    def setUp(self):
        super().setUp()
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def _png(self, largura=2400, altura=1200, modo='RGB'):
        saida = BytesIO()
        Image.new(modo, (largura, altura), 'purple').save(saida, 'PNG')
        return SimpleUploadedFile('foto.png', saida.getvalue(), content_type='image/png')

    def test_envia_reduz_e_devolve_url(self):
        self.entrar(self.pesquisadora)
        with override_settings(MEDIA_ROOT=self.pasta):
            dados = self.client.post(reverse('blog:painel_imagem'), {'imagem': self._png()}).json()
        self.assertTrue(dados['url'].startswith('/media/blog/'))
        self.assertTrue(dados['url'].endswith('.jpg'))
        caminho = self.pasta + dados['url'].removeprefix('/media')
        with Image.open(caminho) as salva:
            self.assertEqual(salva.size, (1600, 800))
        # A URL devolvida passa pela limpeza do conteúdo.
        self.assertIn(dados['url'], limpar(f'<img src="{dados["url"]}">'))

    def test_transparencia_vira_png(self):
        self.entrar(self.pesquisadora)
        with override_settings(MEDIA_ROOT=self.pasta):
            dados = self.client.post(reverse('blog:painel_imagem'), {'imagem': self._png(10, 10, 'RGBA')}).json()
        self.assertTrue(dados['url'].endswith('.png'))

    def test_arquivo_que_nao_e_imagem(self):
        self.entrar(self.pesquisadora)
        falso = SimpleUploadedFile('x.png', b'<script>alert(1)</script>', content_type='image/png')
        with override_settings(MEDIA_ROOT=self.pasta):
            resposta = self.client.post(reverse('blog:painel_imagem'), {'imagem': falso})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json(), {'detail': imagens.MENSAGEM_FORMATO})

    def test_imagem_acima_do_limite(self):
        self.entrar(self.pesquisadora)
        pesada = SimpleUploadedFile('x.png', b'0' * (imagens.MAX_BYTES + 1), content_type='image/png')
        with override_settings(MEDIA_ROOT=self.pasta):
            resposta = self.client.post(reverse('blog:painel_imagem'), {'imagem': pesada})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json(), {'detail': imagens.MENSAGEM_PESADA})

    def test_usuario_comum_nao_envia_imagem(self):
        self.entrar(self.comum)
        with override_settings(MEDIA_ROOT=self.pasta):
            resposta = self.client.post(reverse('blog:painel_imagem'), {'imagem': self._png(10, 10)})
        self.assertEqual(resposta.status_code, 403)
