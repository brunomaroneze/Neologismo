from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from detector.models import FichaPessoal
from neologismo.models import Contexto, Neologismo

Usuario = get_user_model()
SENHA = 'SenhaBemForte123'


def criar_verbete(autor, titulo, status=Neologismo.APROVADO, **extra):
    dados = {
        'classe_gramatical': 'SUBSTANTIVO FEMININO',
        'definicao': f'Definição de {titulo} com tamanho suficiente.',
        'tags': ['Internetês'],
    }
    dados.update(extra)
    return Neologismo.objects.create(autor=autor, titulo=titulo, status=status, **dados)


class BaseWeb(TestCase):
    def setUp(self):
        # Limites e facetas vivem no cache; cada teste começa do zero.
        cache.clear()
        self.autor = Usuario.objects.create_user('autora', email='autora@exemplo.com', password=SENHA)
        self.equipe = Usuario.objects.create_user('moderadora', email='mod@exemplo.com', password=SENHA, is_staff=True)


class ConsultaTests(BaseWeb):
    def test_inicio_mostra_so_aprovados(self):
        criar_verbete(self.autor, 'Biscoitar')
        criar_verbete(self.autor, 'Escondido', Neologismo.PENDENTE)

        resposta = self.client.get(reverse('web:inicio'))

        self.assertContains(resposta, 'Biscoitar')
        self.assertNotContains(resposta, 'Escondido')

    def test_busca_ignora_acento(self):
        criar_verbete(self.autor, 'Você-mesmo')
        criar_verbete(self.autor, 'Outro')

        resposta = self.client.get(reverse('web:inicio'), {'q': 'voce'})

        self.assertContains(resposta, 'você-mesmo')
        self.assertNotContains(resposta, '>outro<')

    def test_filtro_por_tag_aceita_sem_acento(self):
        criar_verbete(self.autor, 'Comtag', tags=['Gíria'])
        criar_verbete(self.autor, 'Semtag', tags=['Outra'])

        resposta = self.client.get(reverse('web:inicio'), {'tag': 'giria'})

        self.assertContains(resposta, 'comtag')
        self.assertNotContains(resposta, 'semtag')

    def test_inicio_mostra_12_e_carregar_mais(self):
        for i in range(30):
            criar_verbete(self.autor, f'Palavra{i:02d}')

        resposta = self.client.get(reverse('web:inicio'))

        self.assertEqual(len(resposta.context['pagina'].object_list), 12)
        self.assertContains(resposta, 'href="?pagina=2#explorar" data-carregar-mais')
        self.assertContains(resposta, 'data-ver-menos hidden')

    def test_carregar_mais_parcial_traz_so_os_cards(self):
        for i in range(30):
            criar_verbete(self.autor, f'Palavra{i:02d}', tags=['Gíria'])

        resposta = self.client.get(reverse('web:inicio'), {'tag': 'Gíria', 'pagina': 2, 'parcial': '1'})

        self.assertNotContains(resposta, '<html')
        self.assertEqual(resposta.content.decode().count('class="card"'), 12)
        self.assertContains(resposta, 'data-proxima="?tag=G%C3%ADria&amp;pagina=3"')

    def test_paginacao_numerada_em_minhas_palavras(self):
        for i in range(25):
            criar_verbete(self.autor, f'Meu{i:02d}', Neologismo.PENDENTE)
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:meus_envios'))

        self.assertContains(resposta, 'Página 1 de 2')
        self.assertContains(resposta, 'aria-label="Próxima página"')

    def test_pagina_do_verbete_tem_citacoes_e_previa_de_link(self):
        verbete = criar_verbete(self.autor, 'Cringe')
        Contexto.objects.create(neologismo=verbete, citacao='Foi muito cringe.', fonte='Jornal X')

        resposta = self.client.get(reverse('web:verbete', args=[verbete.pk]))

        self.assertContains(resposta, 'Foi muito cringe.')
        self.assertContains(resposta, 'Jornal X')
        self.assertContains(resposta, 'Citação registrada')
        self.assertContains(resposta, 'property="og:title"')

    def test_verbete_pendente_e_404_para_o_publico_e_visivel_ao_autor(self):
        verbete = criar_verbete(self.autor, 'Rascunho', Neologismo.PENDENTE)
        url = reverse('web:verbete', args=[verbete.pk])

        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.login(username='autora', password=SENHA)
        resposta = self.client.get(url)
        self.assertContains(resposta, 'Em moderação.')
        self.assertContains(resposta, 'noindex')

    def test_sitemap_lista_so_aprovados(self):
        publicado = criar_verbete(self.autor, 'Publicado')
        pendente = criar_verbete(self.autor, 'Pendente', Neologismo.PENDENTE)

        resposta = self.client.get(reverse('web:sitemap'))

        self.assertEqual(resposta['Content-Type'], 'application/xml')
        self.assertContains(resposta, f'/neologismo/{publicado.pk}<')
        self.assertNotContains(resposta, f'/neologismo/{pendente.pk}<')

    def test_paginas_institucionais(self):
        for nome in (
            'web:o_que_e_neologismo', 'web:sobre', 'web:equipe', 'web:publicacoes', 'web:bibliografia', 'web:robots',
            'web:privacidade', 'web:termos',
        ):
            with self.subTest(nome=nome):
                self.assertEqual(self.client.get(reverse(nome)).status_code, 200)

    def test_o_que_e_um_neologismo(self):
        destino = reverse('web:o_que_e_neologismo')
        # Botão da página inicial, menu e rodapé.
        self.assertContains(self.client.get(reverse('web:inicio')), f'href="{destino}"', count=3)
        self.assertContains(self.client.get(destino), f'href="{destino}" aria-current="page"')
        self.assertContains(self.client.get(reverse('web:sitemap')), f'{destino}<')
        # O texto era um post do blog: o endereço antigo continua valendo.
        self.assertRedirects(self.client.get('/blog/o-que-e-um-neologismo'), destino, status_code=301)

    @override_settings(CONTATO_EMAIL='contato@exemplo.com')
    def test_privacidade_e_termos_com_contato_e_links(self):
        for nome in ('web:privacidade', 'web:termos'):
            with self.subTest(nome=nome):
                self.assertContains(self.client.get(reverse(nome)), 'mailto:contato@exemplo.com')
        # Links no rodapé de todas as páginas e no cadastro.
        for pagina in (reverse('web:inicio'), reverse('account_signup')):
            with self.subTest(pagina=pagina):
                resposta = self.client.get(pagina)
                self.assertContains(resposta, f'href="{reverse("web:privacidade")}"')
                self.assertContains(resposta, f'href="{reverse("web:termos")}"')


class NomeNaoDivulgadoTests(BaseWeb):
    """Quem sugere ou elabora um verbete não aparece no site nem na API pública."""

    def setUp(self):
        super().setUp()
        self.contribuidora = Usuario.objects.create_user(
            'contribuidora_sigilosa', email='sigilo@exemplo.com', password=SENHA,
        )
        self.verbete = criar_verbete(
            self.contribuidora, 'Biscoitar', elaborado_por='Elaboradora Interna',
            contexto_uso='Ela vive biscoitando nas redes.',
        )
        Contexto.objects.create(
            neologismo=self.verbete, citacao='Ela vive biscoitando nas redes.', fonte='Jornal Exemplo',
        )

    def test_paginas_publicas_nao_mostram_nomes(self):
        for url in (reverse('web:inicio'), reverse('web:verbete', args=[self.verbete.pk])):
            with self.subTest(url=url):
                resposta = self.client.get(url)
                self.assertContains(resposta, 'biscoitar')
                self.assertNotContains(resposta, 'contribuidora_sigilosa')
                self.assertNotContains(resposta, 'Elaboradora Interna')

    def test_card_atribui_a_citacao_a_fonte(self):
        self.assertContains(self.client.get(reverse('web:inicio')), '— Jornal Exemplo')

    def test_api_publica_nao_expoe_autoria(self):
        dados = self.client.get(reverse('neologismo-detail', args=[self.verbete.pk])).json()
        for campo in ('autor', 'autor_nome', 'elaborado_por'):
            self.assertNotIn(campo, dados)

    def test_moderacao_ve_a_autoria(self):
        self.client.force_login(self.equipe)
        dados = self.client.get(reverse('neologismo-detail', args=[self.verbete.pk])).json()
        self.assertEqual(dados['autor_nome'], 'contribuidora_sigilosa')
        self.assertEqual(dados['elaborado_por'], 'Elaboradora Interna')


class VerbeteSemDefinicaoTests(BaseWeb):
    def test_pagina_do_verbete_sem_definicao(self):
        """Issue #50: verbete registrado pela equipe sem definição."""
        verbete = criar_verbete(self.autor, 'Desver', definicao='')

        resposta = self.client.get(reverse('web:verbete', args=[verbete.pk]))

        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'verbete__definicao')
        self.assertContains(resposta, 'neologismo do português brasileiro registrado no Neoscópio')


class AssistenteTests(BaseWeb):
    def test_respostas_prontas_em_todas_as_paginas(self):
        for nome in ('web:inicio', 'web:sobre', 'web:equipe'):
            resposta = self.client.get(reverse(nome))

            self.assertContains(resposta, 'data-assistente-abrir')
            self.assertContains(resposta, 'data-resposta="aprovacao"')
            self.assertContains(resposta, 'pamola-96.png')


class CurtirTests(BaseWeb):
    def test_curtir_exige_login(self):
        verbete = criar_verbete(self.autor, 'Tankar')

        resposta = self.client.post(reverse('web:curtir', args=[verbete.pk]))

        self.assertRedirects(resposta, f"{reverse('account_login')}?next={reverse('web:curtir', args=[verbete.pk])}", fetch_redirect_response=False)
        self.assertEqual(verbete.likes.count(), 0)

    def test_curtir_alterna_e_responde_json(self):
        verbete = criar_verbete(self.autor, 'Tankar')
        self.client.login(username='autora', password=SENHA)
        url = reverse('web:curtir', args=[verbete.pk])

        primeira = self.client.post(url, HTTP_ACCEPT='application/json')
        segunda = self.client.post(url, HTTP_ACCEPT='application/json')

        self.assertEqual(primeira.json(), {'curtido': True, 'total': 1})
        self.assertEqual(segunda.json(), {'curtido': False, 'total': 0})

    def test_curtir_sem_javascript_volta_para_a_pagina(self):
        verbete = criar_verbete(self.autor, 'Tankar')
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.post(reverse('web:curtir', args=[verbete.pk]), {'next': '/?q=tankar'})

        self.assertRedirects(resposta, '/?q=tankar', fetch_redirect_response=False)

    def test_next_externo_e_ignorado(self):
        verbete = criar_verbete(self.autor, 'Tankar')
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.post(reverse('web:curtir', args=[verbete.pk]), {'next': 'https://malicioso.example/'})

        self.assertRedirects(resposta, reverse('web:inicio'), fetch_redirect_response=False)


class EnvioTests(BaseWeb):
    def test_envio_valido_fica_pendente_com_abonacoes(self):
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.post(reverse('web:enviar'), {
            'titulo': '  Desver  ',
            'classe_gramatical': 'Verbo transitivo direto',
            'definicao': 'Fazer de conta que não viu algo constrangedor.',
            'contexto_uso': '',
            'tags': 'Internetês, internetês ,Gíria',
            'citacao': ['Vou desver essa cena.', ''],
            'fonte': ['Perfil no X', ''],
            'link': ['https://exemplo.com/a', ''],
        })

        self.assertRedirects(resposta, f"{reverse('web:enviar')}?enviado=1", fetch_redirect_response=False)
        verbete = Neologismo.objects.get(titulo='Desver')
        self.assertEqual(verbete.status, Neologismo.PENDENTE)
        self.assertEqual(verbete.autor, self.autor)
        self.assertEqual(verbete.tags, ['Internetês', 'Gíria'])
        self.assertEqual(list(verbete.contextos.values_list('citacao', flat=True)), ['Vou desver essa cena.'])

    def test_envio_invalido_mostra_erros_e_preserva_valores(self):
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.post(reverse('web:enviar'), {
            'titulo': 'Ok',
            'classe_gramatical': 'Verbo',
            'definicao': 'curta',
            'tags': '',
            'citacao': [''], 'fonte': [''], 'link': [''],
        })

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Descreva o significado com pelo menos 10 caracteres.')
        self.assertContains(resposta, 'Revise os campos destacados abaixo.')
        self.assertContains(resposta, 'value="Ok"')
        self.assertFalse(Neologismo.objects.exists())

    def test_envio_exige_login(self):
        self.assertContains(self.client.get(reverse('web:enviar')), 'Entre para enviar')

        resposta = self.client.post(reverse('web:enviar'), {'titulo': 'X'})
        self.assertRedirects(resposta, f"{reverse('account_login')}?next={reverse('web:enviar')}", fetch_redirect_response=False)
        self.assertFalse(Neologismo.objects.exists())

    def _ficha(self, usuario):
        return FichaPessoal.objects.create(
            usuario=usuario, palavra='desver', classe_gramatical='Verbo',
            definicao='Fingir que não viu algo constrangedor.',
            abonacao='Vou desver essa cena.', fonte='Perfil no X',
        )

    def test_ficha_pessoal_preenche_o_envio_sem_enviar(self):
        """Usuário comum que quer colaborar: a ficha só vira envio no POST."""
        ficha = self._ficha(self.autor)
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:enviar'), {'ficha': ficha.pk})

        self.assertContains(resposta, 'value="desver"')
        self.assertContains(resposta, 'Fingir que não viu algo constrangedor.')
        self.assertContains(resposta, 'Vou desver essa cena.')
        self.assertContains(resposta, 'value="Perfil no X"')
        self.assertFalse(Neologismo.objects.exists())
        self.assertTrue(FichaPessoal.objects.filter(pk=ficha.pk).exists())

    def test_ficha_de_outra_pessoa_nao_abre(self):
        ficha = self._ficha(self.equipe)
        self.client.login(username='autora', password=SENHA)

        self.assertEqual(self.client.get(reverse('web:enviar'), {'ficha': ficha.pk}).status_code, 404)
        self.assertEqual(self.client.get(reverse('web:enviar'), {'ficha': 'abc'}).status_code, 404)

    def test_lista_de_fichas_oferece_envio(self):
        ficha = self._ficha(self.autor)
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:fichas'))

        self.assertContains(resposta, f"{reverse('web:enviar')}?ficha={ficha.pk}")

    def test_meus_envios_mostra_motivo_da_rejeicao(self):
        criar_verbete(self.autor, 'Recusado', Neologismo.REJEITADO, motivo_rejeicao='Falta fonte verificável.')
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:meus_envios'), {'status': 'rejeitado'})

        self.assertContains(resposta, 'Falta fonte verificável.')


class ModeracaoTests(BaseWeb):
    def setUp(self):
        super().setUp()
        self.professora = Usuario.objects.create_user(
            'professora', email='prof@exemplo.com', password=SENHA, is_admin=True,
        )

    def test_moderador_nao_aprova_rejeita_nem_reativa(self):
        pendente = criar_verbete(self.autor, 'Novo', Neologismo.PENDENTE)
        rejeitado = criar_verbete(self.autor, 'Velho', Neologismo.REJEITADO)
        self.client.login(username='moderadora', password=SENHA)

        for verbete, acao, dados in ((pendente, 'aprovar', {}),
                                     (pendente, 'rejeitar', {'motivo': 'Motivo qualquer.'}),
                                     (rejeitado, 'reativar', {})):
            resposta = self.client.post(reverse('web:moderar', args=[verbete.pk, acao]), dados)
            self.assertEqual(resposta.status_code, 403)
        resposta = self.client.post(reverse('web:painel_lote'), {'acao': 'aprovar', 'ids': [pendente.pk]})
        self.assertEqual(resposta.status_code, 403)

        pendente.refresh_from_db()
        rejeitado.refresh_from_db()
        self.assertEqual((pendente.status, rejeitado.status), (Neologismo.PENDENTE, Neologismo.REJEITADO))
        self.assertEqual(len(mail.outbox), 0)

    def test_moderador_edita_mas_nao_aprova_pela_edicao(self):
        verbete = criar_verbete(self.autor, 'Biscoiter', Neologismo.PENDENTE)
        self.client.login(username='moderadora', password=SENHA)
        url = reverse('web:painel_editar_verbete', args=[verbete.pk])

        self.assertNotContains(self.client.get(url), 'Salvar e aprovar')
        self.client.post(url, {
            'titulo': 'Biscoitar', 'classe_gramatical': 'Verbo', 'tipologia': '',
            'definicao': 'Buscar elogios nas redes sociais.', 'contexto_uso': '', 'elaborado_por': '',
            'tags': '', 'aprovar': '1',
        })

        verbete.refresh_from_db()
        self.assertEqual(verbete.titulo, 'Biscoitar')
        self.assertEqual(verbete.status, Neologismo.PENDENTE)

    def test_moderador_ve_a_fila_sem_botoes_de_decisao(self):
        criar_verbete(self.autor, 'Novo', Neologismo.PENDENTE)
        self.client.login(username='moderadora', password=SENHA)

        resposta = self.client.get(reverse('web:painel_verbetes'), {'status': 'pendente'})

        self.assertContains(resposta, 'Novo')
        self.assertNotContains(resposta, 'Aprovar marcados')
        self.assertNotContains(resposta, '>Aprovar<', html=False)

    def test_usuario_comum_recebe_403(self):
        self.client.login(username='autora', password=SENHA)
        self.assertEqual(self.client.get(reverse('web:moderacao')).status_code, 403)
        self.assertEqual(self.client.get(reverse('web:painel_verbetes')).status_code, 403)

    def test_aprovar_publica_e_avisa_o_autor(self):
        verbete = criar_verbete(self.autor, 'Novo', Neologismo.PENDENTE)
        self.client.login(username='professora', password=SENHA)

        resposta = self.client.post(
            reverse('web:moderar', args=[verbete.pk, 'aprovar']),
            {'voltar': '/admin-painel?status=pendente'},
        )

        self.assertRedirects(resposta, '/admin-painel?status=pendente', fetch_redirect_response=False)
        verbete.refresh_from_db()
        self.assertEqual(verbete.status, Neologismo.APROVADO)
        self.assertEqual(verbete.moderado_por, self.professora)
        self.assertEqual(len(mail.outbox), 1)

    def test_rejeitar_exige_motivo(self):
        verbete = criar_verbete(self.autor, 'Novo', Neologismo.PENDENTE)
        self.client.login(username='professora', password=SENHA)
        url = reverse('web:moderar', args=[verbete.pk, 'rejeitar'])

        self.client.post(url, {'motivo': 'não'})
        verbete.refresh_from_db()
        self.assertEqual(verbete.status, Neologismo.PENDENTE)

        self.client.post(url, {'motivo': 'Já existe um verbete equivalente.'})
        verbete.refresh_from_db()
        self.assertEqual(verbete.status, Neologismo.REJEITADO)
        self.assertEqual(verbete.motivo_rejeicao, 'Já existe um verbete equivalente.')

    def test_moderacao_por_get_nao_altera_nada(self):
        verbete = criar_verbete(self.autor, 'Novo', Neologismo.PENDENTE)
        self.client.login(username='professora', password=SENHA)

        resposta = self.client.get(reverse('web:moderar', args=[verbete.pk, 'aprovar']))

        self.assertEqual(resposta.status_code, 405)
        verbete.refresh_from_db()
        self.assertEqual(verbete.status, Neologismo.PENDENTE)


class ContaTests(BaseWeb):
    """Contas pelo django-allauth: confirmação de e-mail obrigatória."""

    def setUp(self):
        super().setUp()
        # Contas criadas direto no banco (fora do fluxo do allauth) já entram
        # com o e-mail confirmado, para os demais testes poderem logar.
        for usuario in (self.autor, self.equipe):
            EmailAddress.objects.create(user=usuario, email=usuario.email, primary=True, verified=True)

    def cadastrar(self, **extra):
        dados = {
            'username': 'nova', 'email': 'nova@exemplo.com',
            'password1': SENHA, 'password2': SENHA,
        }
        dados.update(extra)
        return self.client.post(reverse('account_signup'), dados)

    def test_cadastro_envia_confirmacao_e_nao_entra_antes(self):
        resposta = self.cadastrar()

        self.assertRedirects(resposta, reverse('account_email_verification_sent'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('nova@exemplo.com', mail.outbox[0].to)

        # Tentar entrar antes de confirmar reenvia a confirmação e não loga.
        self.client.post(reverse('account_login'), {'login': 'nova', 'password': SENHA})
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_confirmar_email_libera_a_conta(self):
        self.cadastrar()
        endereco = EmailAddress.objects.get(email='nova@exemplo.com')
        chave = EmailConfirmationHMAC(endereco).key

        # O GET só mostra o botão de confirmar (antivírus abrem links sozinhos).
        self.client.get(reverse('account_confirm_email', args=[chave]))
        endereco.refresh_from_db()
        self.assertFalse(endereco.verified)

        self.client.post(reverse('account_confirm_email', args=[chave]))
        endereco.refresh_from_db()
        self.assertTrue(endereco.verified)

    def test_login_por_usuario_ou_email_e_logout(self):
        for identificador in ('autora', 'autora@exemplo.com'):
            with self.subTest(identificador=identificador):
                self.client.logout()
                resposta = self.client.post(reverse('account_login'), {'login': identificador, 'password': SENHA})
                self.assertRedirects(resposta, '/', fetch_redirect_response=False)
                self.assertIn('_auth_user_id', self.client.session)

        self.client.post(reverse('account_logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_cadastro_com_email_existente_nao_revela_nem_duplica(self):
        """Quem tenta cadastrar um e-mail alheio vê a mesma tela de sempre;
        o dono do e-mail recebe um aviso. A página não serve para descobrir
        quem tem conta."""
        resposta = self.cadastrar(username='outra', email='AUTORA@exemplo.com')

        self.assertRedirects(resposta, reverse('account_email_verification_sent'), fetch_redirect_response=False)
        self.assertFalse(Usuario.objects.filter(username='outra').exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('autora@exemplo.com', [e.lower() for e in mail.outbox[0].to])

    def test_enderecos_antigos_redirecionam(self):
        for antigo, novo in (
            ('/login?next=/enviar', '/conta/login/?next=%2Fenviar'),
            ('/cadastro', '/conta/signup/'),
            ('/recuperar-senha', '/conta/password/reset/'),
            ('/redefinir-senha/abc/def', '/conta/password/reset/'),
        ):
            with self.subTest(antigo=antigo):
                self.assertRedirects(self.client.get(antigo), novo, fetch_redirect_response=False)

    def test_botoes_sociais_so_com_credenciais(self):
        with override_settings(SOCIALACCOUNT_PROVIDERS={}):
            self.assertNotContains(self.client.get(reverse('account_login')), 'Continuar com')
        com_google = {'google': {'APPS': [{'client_id': 'x', 'secret': 'y'}]}}
        with override_settings(SOCIALACCOUNT_PROVIDERS=com_google):
            resposta = self.client.get(reverse('account_login'))
            self.assertContains(resposta, 'Continuar com Google')
            self.assertNotContains(resposta, 'Continuar com Facebook')

    def test_recuperar_senha_nao_revela_se_o_email_existe(self):
        existe = self.client.post(reverse('account_reset_password'), {'email': 'autora@exemplo.com'})
        nao_existe = self.client.post(reverse('account_reset_password'), {'email': 'ninguem@exemplo.com'})

        self.assertRedirects(existe, reverse('account_reset_password_done'), fetch_redirect_response=False)
        self.assertRedirects(nao_existe, reverse('account_reset_password_done'), fetch_redirect_response=False)


class PainelTests(BaseWeb):
    """Painel do administrador: moderação, usuários e equipe."""

    def setUp(self):
        super().setUp()
        self.admin = Usuario.objects.create_user('chefe', email='chefe@exemplo.com', password=SENHA, is_admin=True)

    def test_moderador_ve_verbetes_mas_nao_usuarios_nem_equipe(self):
        self.client.login(username='moderadora', password=SENHA)
        self.assertEqual(self.client.get(reverse('web:moderacao')).status_code, 200)
        self.assertEqual(self.client.get(reverse('web:painel_verbetes')).status_code, 200)
        self.assertEqual(self.client.get(reverse('web:painel_usuarios')).status_code, 403)
        self.assertEqual(self.client.get(reverse('web:painel_equipe')).status_code, 403)

    def test_aprovar_em_lote(self):
        a = criar_verbete(self.autor, 'Um', Neologismo.PENDENTE)
        b = criar_verbete(self.autor, 'Dois', Neologismo.PENDENTE)
        criar_verbete(self.autor, 'Tres', Neologismo.PENDENTE)
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_lote'), {'acao': 'aprovar', 'ids': [a.pk, b.pk]})

        self.assertEqual(
            dict(Neologismo.objects.values_list('titulo', 'status')),
            {'Um': 'aprovado', 'Dois': 'aprovado', 'Tres': 'pendente'},
        )
        self.assertEqual(len(mail.outbox), 2)

    def test_rejeitar_em_lote_exige_motivo(self):
        a = criar_verbete(self.autor, 'Um', Neologismo.PENDENTE)
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_lote'), {'acao': 'rejeitar', 'ids': [a.pk], 'motivo': ''})
        a.refresh_from_db()
        self.assertEqual(a.status, Neologismo.PENDENTE)

        self.client.post(reverse('web:painel_lote'), {'acao': 'rejeitar', 'ids': [a.pk], 'motivo': 'Falta abonação com fonte.'})
        a.refresh_from_db()
        self.assertEqual(a.status, Neologismo.REJEITADO)
        self.assertEqual(a.motivo_rejeicao, 'Falta abonação com fonte.')

    def test_editar_e_aprovar(self):
        verbete = criar_verbete(self.autor, 'Biscoiter', Neologismo.PENDENTE)
        self.client.login(username='chefe', password=SENHA)

        resposta = self.client.post(reverse('web:painel_editar_verbete', args=[verbete.pk]), {
            'titulo': 'Biscoitar', 'classe_gramatical': 'Verbo intransitivo', 'tipologia': 'derivação sufixal',
            'definicao': 'Buscar elogios nas redes sociais.', 'contexto_uso': '', 'elaborado_por': '',
            'tags': 'Internetês, Gíria', 'aprovar': '1',
        })

        self.assertEqual(resposta.status_code, 302)
        verbete.refresh_from_db()
        self.assertEqual(verbete.titulo, 'Biscoitar')
        self.assertEqual(verbete.tags, ['Internetês', 'Gíria'])
        self.assertEqual(verbete.status, Neologismo.APROVADO)

    def test_editar_valida_como_o_envio(self):
        verbete = criar_verbete(self.autor, 'Algo', Neologismo.PENDENTE)
        self.client.login(username='moderadora', password=SENHA)

        resposta = self.client.post(reverse('web:painel_editar_verbete', args=[verbete.pk]), {
            'titulo': 'Algo', 'classe_gramatical': 'Verbo', 'definicao': 'curta', 'tags': '',
        })

        self.assertContains(resposta, 'Descreva o significado com ao menos 10 caracteres.')

    def test_admin_muda_papel_e_nao_mexe_na_propria_conta(self):
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_usuario_acao', args=[self.autor.pk, 'papel']), {'papel': 'pesquisador'})
        self.autor.refresh_from_db()
        self.assertTrue(self.autor.is_staff)
        self.assertFalse(self.autor.is_admin)

        self.client.post(reverse('web:painel_usuario_acao', args=[self.admin.pk, 'papel']), {'papel': 'comum'})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_admin)

    def test_lista_de_usuarios_usa_os_tipos_da_issue_52(self):
        self.client.login(username='chefe', password=SENHA)

        resposta = self.client.get(reverse('web:painel_usuarios'))

        for rotulo in ('Usuário comum', 'Pesquisador', 'Administrador', 'Pesquisadores', 'Usuários comuns'):
            self.assertContains(resposta, rotulo)
        self.assertNotContains(resposta, 'Moderador')

        filtrada = self.client.get(reverse('web:painel_usuarios'), {'papel': 'pesquisador'})
        self.assertContains(filtrada, 'moderadora')
        self.assertNotContains(filtrada, '<strong>autora</strong>')

    def test_rebaixar_administrador_tira_o_acesso_de_moderacao(self):
        outro = Usuario.objects.create_user('outro', password=SENHA, is_admin=True)
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_usuario_acao', args=[outro.pk, 'papel']), {'papel': 'comum'})

        outro.refresh_from_db()
        self.assertFalse(outro.is_admin)
        self.assertFalse(outro.is_staff)

    def test_desativar_e_confirmar_email(self):
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_usuario_acao', args=[self.autor.pk, 'confirmar-email']))
        self.assertTrue(EmailAddress.objects.filter(user=self.autor, verified=True).exists())

        self.client.post(reverse('web:painel_usuario_acao', args=[self.autor.pk, 'desativar']))
        self.autor.refresh_from_db()
        self.assertFalse(self.autor.is_active)

    def test_adicionar_membro_com_foto_reduz_para_400(self):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .models import MembroEquipe

        bruta = BytesIO()
        Image.new('RGB', (1200, 800), (102, 0, 102)).save(bruta, 'PNG')
        foto = SimpleUploadedFile('retrato.png', bruta.getvalue(), content_type='image/png')
        self.client.login(username='chefe', password=SENHA)

        resposta = self.client.post(reverse('web:painel_membro_novo'), {
            'nome': 'Nova Pesquisadora', 'funcao': 'Graduanda em Letras', 'bio': '', 'grupo': 'integrante', 'ativo': 'on', 'foto': foto,
        })

        self.assertRedirects(resposta, reverse('web:painel_equipe'), fetch_redirect_response=False)
        membro = MembroEquipe.objects.get(nome='Nova Pesquisadora')
        try:
            with Image.open(membro.foto.path) as salva:
                self.assertEqual(salva.size, (400, 400))
                self.assertEqual(salva.format, 'JPEG')
            self.assertContains(self.client.get(reverse('web:equipe')), 'Nova Pesquisadora')
        finally:
            membro.foto.delete(save=False)

    def test_foto_que_nao_e_imagem_e_recusada(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .models import MembroEquipe

        falsa = SimpleUploadedFile('foto.jpg', b'<?php echo 1; ?>', content_type='image/jpeg')
        self.client.login(username='chefe', password=SENHA)

        resposta = self.client.post(reverse('web:painel_membro_novo'), {
            'nome': 'Teste', 'funcao': 'Teste', 'ativo': 'on', 'foto': falsa,
        })

        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(MembroEquipe.objects.filter(nome='Teste').exists())

    def test_reordenar_e_remover_membro(self):
        from .models import MembroEquipe

        MembroEquipe.objects.all().delete()
        a = MembroEquipe.objects.create(nome='Ana', funcao='x', ordem=10)
        b = MembroEquipe.objects.create(nome='Bia', funcao='x', ordem=20)
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_membro_mover', args=[b.pk, 'subir']))
        self.assertEqual(list(MembroEquipe.objects.values_list('nome', flat=True)), ['Bia', 'Ana'])

        self.client.post(reverse('web:painel_membro_remover', args=[a.pk]))
        self.assertEqual(list(MembroEquipe.objects.values_list('nome', flat=True)), ['Bia'])

    def test_integrantes_e_ex_integrantes(self):
        from .models import MembroEquipe

        MembroEquipe.objects.all().delete()
        MembroEquipe.objects.create(nome='Ana Atual', funcao='x', ordem=10)
        bia = MembroEquipe.objects.create(nome='Bia Antiga', funcao='x', ordem=20)
        cris = MembroEquipe.objects.create(nome='Cris Atual', funcao='x', ordem=30)
        self.client.login(username='chefe', password=SENHA)

        self.client.post(reverse('web:painel_membro_grupo', args=[bia.pk]))
        bia.refresh_from_db()
        self.assertEqual(bia.grupo, MembroEquipe.EX_INTEGRANTE)

        # Subir Cris troca com Ana, não com a ex-integrante Bia.
        self.client.post(reverse('web:painel_membro_mover', args=[cris.pk, 'subir']))
        integrantes = MembroEquipe.objects.filter(grupo=MembroEquipe.INTEGRANTE)
        self.assertEqual(list(integrantes.values_list('nome', flat=True)), ['Cris Atual', 'Ana Atual'])

        pagina = self.client.get(reverse('web:equipe'))
        self.assertEqual([m.nome for m in pagina.context['integrantes']], ['Cris Atual', 'Ana Atual'])
        self.assertEqual([m.nome for m in pagina.context['ex_integrantes']], ['Bia Antiga'])
        self.assertContains(pagina, 'Ex-integrantes')

        self.client.post(reverse('web:painel_membro_grupo', args=[bia.pk]))
        bia.refresh_from_db()
        self.assertEqual(bia.grupo, MembroEquipe.INTEGRANTE)
        self.assertNotContains(self.client.get(reverse('web:equipe')), 'Ex-integrantes')


class PerfilTests(BaseWeb):
    def setUp(self):
        super().setUp()
        EmailAddress.objects.create(user=self.autor, email=self.autor.email, primary=True, verified=True)

    def test_perfil_exige_login(self):
        resposta = self.client.get(reverse('web:perfil'))
        self.assertEqual(resposta.status_code, 302)

    def test_atualiza_nome_e_mostra_resumo(self):
        verbete = criar_verbete(self.autor, 'Publicado')
        verbete.likes.add(self.equipe)
        criar_verbete(self.autor, 'Pendente', Neologismo.PENDENTE)
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:perfil'))
        self.assertEqual(resposta.context['enviados'], 2)
        self.assertEqual(resposta.context['publicados'], 1)
        self.assertEqual(resposta.context['curtidas_recebidas'], 1)

        self.client.post(reverse('web:perfil'), {'first_name': 'Ana', 'last_name': 'Souza'})
        self.autor.refresh_from_db()
        self.assertEqual(self.autor.get_full_name(), 'Ana Souza')

    def test_lista_os_verbetes_curtidos(self):
        curtido = criar_verbete(self.equipe, 'Curtido')
        criar_verbete(self.equipe, 'Outro')
        curtido.likes.add(self.autor)
        self.client.login(username='autora', password=SENHA)

        resposta = self.client.get(reverse('web:perfil'))

        self.assertEqual([v.titulo for v in resposta.context['curtidos']], ['Curtido'])

    def test_alterar_senha(self):
        self.client.login(username='autora', password=SENHA)
        nova = 'OutraSenhaForte456'

        resposta = self.client.post(reverse('account_change_password'), {
            'oldpassword': SENHA, 'password1': nova, 'password2': nova,
        })

        self.assertEqual(resposta.status_code, 302)
        self.autor.refresh_from_db()
        self.assertTrue(self.autor.check_password(nova))


class CriarAdminTests(TestCase):
    def test_cria_admin_sem_senha_com_email_confirmado_e_link(self):
        from io import StringIO

        from django.core.management import call_command

        saida = StringIO()
        call_command('criar_admin', 'bruno', 'Bruno@Exemplo.com', '--nome', 'Bruno Maroneze', stdout=saida)

        usuario = Usuario.objects.get(username='bruno')
        self.assertTrue(usuario.is_admin)
        self.assertTrue(usuario.is_staff)
        self.assertFalse(usuario.has_usable_password())
        self.assertEqual(usuario.get_full_name(), 'Bruno Maroneze')
        self.assertTrue(EmailAddress.objects.filter(user=usuario, email='bruno@exemplo.com', verified=True).exists())

        link = saida.getvalue().strip().splitlines()[-1]
        self.assertIn('/conta/password/reset/key/', link)
        caminho = link.split('://', 1)[1].split('/', 1)[1]
        resposta = self.client.get('/' + caminho, follow=True)
        self.assertContains(resposta, 'name="password1"')

    def test_nao_rouba_email_de_outra_conta(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError

        Usuario.objects.create_user('ana', email='ana@exemplo.com', password=SENHA)
        with self.assertRaises(CommandError):
            call_command('criar_admin', 'outra', 'ana@exemplo.com')


class LeiturasTests(BaseWeb):
    """Banco de referências: filtros na página pública e cadastro no painel."""

    def setUp(self):
        super().setUp()
        from .models import AreaTematica, Referencia

        Referencia.objects.all().delete()
        AreaTematica.objects.all().delete()
        self.neologia = AreaTematica.objects.create(nome='Neologia', cor='ameixa')
        self.lexico = AreaTematica.objects.create(nome='Lexicografia', cor='lilas')
        self.alves = Referencia.objects.create(
            area=self.neologia, categoria=Referencia.LIVRO, autoria='ALVES, Ieda Maria',
            titulo='Neologismo: criação lexical', ano=2007, detalhes='3. ed. São Paulo: Ática',
        )
        self.houaiss = Referencia.objects.create(
            area=self.lexico, categoria=Referencia.DICIONARIO, autoria='HOUAISS, Antônio',
            titulo='Dicionário Houaiss', ano=2009,
        )
        self.artigo = Referencia.objects.create(
            area=self.neologia, categoria=Referencia.PERIODICO, autoria='SILVA, Ana',
            titulo='Neologismos na internet', ano=2021, publicado_em='Revista de Letras',
            url='https://exemplo.org/artigo',
        )

    def titulos(self, **params):
        resposta = self.client.get(reverse('web:bibliografia'), params)
        self.assertEqual(resposta.status_code, 200)
        return [r.titulo for r in resposta.context['pagina'].object_list]

    def test_filtros(self):
        self.assertEqual(len(self.titulos()), 3)
        self.assertEqual(set(self.titulos(area=self.lexico.pk)), {'Dicionário Houaiss'})
        self.assertEqual(set(self.titulos(categoria=['livro', 'periodico'])),
                         {'Neologismo: criação lexical', 'Neologismos na internet'})
        self.assertEqual(self.titulos(autor='houaiss'), ['Dicionário Houaiss'])
        self.assertEqual(self.titulos(titulo='criacao'), ['Neologismo: criação lexical'])
        self.assertEqual(set(self.titulos(ano='2005-2010')), {'Neologismo: criação lexical', 'Dicionário Houaiss'})
        self.assertEqual(self.titulos(ano='2021'), ['Neologismos na internet'])
        self.assertEqual(self.titulos(ano='abc'), [])
        self.assertEqual(self.titulos(q='revista de letras'), ['Neologismos na internet'])
        # Valores inválidos são ignorados, não quebram a página.
        self.assertEqual(len(self.titulos(area='999', categoria='xyz', ordem='senha', por_pagina='7')), 3)

    def test_ordenacao_e_paginas(self):
        self.assertEqual(self.titulos(ordem='ano'), ['Neologismo: criação lexical', 'Dicionário Houaiss', 'Neologismos na internet'])
        self.assertEqual(self.titulos(ordem='-ano')[0], 'Neologismos na internet')
        self.assertEqual(self.titulos(ordem='autor')[0], 'Neologismo: criação lexical')
        self.assertEqual(self.titulos(por_pagina=10, pagina=2), self.titulos(por_pagina=10))  # página além do fim

    def test_parcial_traz_so_a_tabela_e_abnt(self):
        resposta = self.client.get(reverse('web:bibliografia'), {'parcial': '1', 'q': 'internet'})

        self.assertNotContains(resposta, '<html')
        self.assertContains(resposta, 'Neologismos na internet. In: <strong>Revista de Letras</strong>. 2021.')
        self.assertNotContains(resposta, 'parcial=1')

    def test_selo_de_nova(self):
        from datetime import timedelta

        from django.utils import timezone

        from .models import Referencia

        Referencia.objects.exclude(pk=self.artigo.pk).update(criada_em=timezone.now() - timedelta(days=90))
        resposta = self.client.get(reverse('web:bibliografia'))

        self.assertContains(resposta, 'class="selo-nova"', count=1)

    def test_duas_listas(self):
        from .models import Referencia

        Referencia.objects.filter(pk=self.houaiss.pk).update(lista=Referencia.PUBLICACOES)

        resposta = self.client.get(reverse('web:publicacoes'))
        self.assertEqual([r.titulo for r in resposta.context['pagina'].object_list], ['Dicionário Houaiss'])
        # O filtro de área mostra só as áreas que têm obras na lista.
        self.assertEqual([a.nome for a in resposta.context['areas']], ['Lexicografia'])
        self.assertContains(resposta, 'Publicações do Neoscópio</h1>')

        # A bibliografia inclui as publicações, também no filtro de área.
        self.assertEqual(len(self.titulos()), 3)
        self.assertEqual(self.titulos(area=self.lexico.pk), ['Dicionário Houaiss'])
        resposta = self.client.get(reverse('web:bibliografia'))
        self.assertEqual([a.nome for a in resposta.context['areas']], ['Lexicografia', 'Neologia'])

    def test_bibliografia_so_com_publicacoes_nao_fica_vazia(self):
        from .models import Referencia

        Referencia.objects.update(lista=Referencia.PUBLICACOES)
        self.assertEqual(len(self.titulos()), 3)
        self.assertContains(self.client.get(reverse('web:bibliografia')), 'data-acervo')

    def test_lista_vazia(self):
        resposta = self.client.get(reverse('web:publicacoes'))
        self.assertContains(resposta, 'Ainda não há publicações cadastradas.')
        self.assertNotContains(resposta, 'data-acervo')

    def test_endereco_antigo_leva_a_bibliografia(self):
        resposta = self.client.get('/indicacoes-de-leitura', {'q': 'internet'})
        self.assertRedirects(
            resposta, reverse('web:bibliografia') + '?q=internet',
            status_code=301, fetch_redirect_response=False,
        )

    def test_menu_com_as_duas_listas(self):
        resposta = self.client.get(reverse('web:bibliografia'))
        self.assertContains(resposta, 'data-submenu')
        self.assertContains(
            resposta,
            f'<a href="{reverse("web:bibliografia")}" aria-current="page">Bibliografia sobre Neologia</a>',
        )
        self.assertContains(resposta, f'href="{reverse("web:publicacoes")}"', count=2)  # menu e rodapé

    def test_painel_adicionar_editar_remover(self):
        from .models import Referencia

        self.client.login(username='moderadora', password=SENHA)
        self.assertEqual(self.client.get(reverse('web:painel_leituras')).status_code, 200)

        resposta = self.client.post(reverse('web:painel_referencia_nova'), {
            'lista': 'publicacoes',
            'area': self.neologia.pk, 'categoria': 'livro', 'autoria': 'BASÍLIO, Margarida.',
            'titulo': 'Formação e classes de palavras.', 'ano': 2004, 'idioma': 'pt',
            'publicado_em': '', 'detalhes': 'São Paulo: Contexto', 'url': '',
        })
        self.assertRedirects(resposta, reverse('web:painel_leituras'), fetch_redirect_response=False)
        nova = Referencia.objects.get(autoria='BASÍLIO, Margarida')
        self.assertEqual(nova.titulo, 'Formação e classes de palavras')
        self.assertEqual(nova.lista, Referencia.PUBLICACOES)

        resposta = self.client.post(reverse('web:painel_referencia', args=[nova.pk]), {
            'lista': 'bibliografia', 'area': self.lexico.pk, 'categoria': 'livro', 'autoria': nova.autoria,
            'titulo': nova.titulo, 'ano': 3000, 'idioma': 'pt',
        })
        self.assertContains(resposta, 'Informe um ano válido')

        self.client.post(reverse('web:painel_referencia_remover', args=[nova.pk]))
        self.assertFalse(Referencia.objects.filter(pk=nova.pk).exists())

    def test_areas_no_painel(self):
        from .models import AreaTematica

        self.client.login(username='moderadora', password=SENHA)
        self.client.post(reverse('web:painel_area_adicionar'), {'nome': 'Ensino', 'cor': 'ceu'})
        ensino = AreaTematica.objects.get(nome='Ensino')

        # Área com referências não pode sumir.
        self.client.post(reverse('web:painel_area_remover', args=[self.neologia.pk]))
        self.assertTrue(AreaTematica.objects.filter(pk=self.neologia.pk).exists())

        self.client.post(reverse('web:painel_area_remover', args=[ensino.pk]))
        self.assertFalse(AreaTematica.objects.filter(pk=ensino.pk).exists())

    def test_so_a_equipe_cadastra(self):
        self.client.login(username='autora', password=SENHA)

        self.assertEqual(self.client.get(reverse('web:painel_leituras')).status_code, 403)
        resposta = self.client.post(reverse('web:painel_referencia_remover', args=[self.alves.pk]))
        self.assertEqual(resposta.status_code, 403)


class SincronizarEquipeTests(TestCase):
    ATUAIS = [
        'Prof. Ana Maria Ribeiro', 'Fernanda Assef', 'Julia Magnavita', 'Matheus Lima',
        'Amanda Candido', 'Igor Varejão', 'Karina Marques', 'Pyetra Werneck',
        'Beatriz Latini - UFMG', 'João Colombo', 'Luis Eduardo', 'Rômulo Ferreira',
        'João Victor Ifran', 'Bruno Maroneze - UFGD',
    ]

    def test_reconhece_quem_ja_existe_e_mantem_a_foto(self):
        from io import StringIO

        from django.core.management import call_command

        from .models import MembroEquipe

        # A migração de dados já cria a equipe; o teste parte do zero.
        MembroEquipe.objects.all().delete()
        for ordem, nome in enumerate(self.ATUAIS):
            MembroEquipe.objects.create(
                nome=nome, funcao='x', ordem=ordem, foto=f'equipe/{ordem}.jpg', bio=f'bio {ordem}',
            )

        call_command('sincronizar_equipe', stdout=StringIO())

        self.assertEqual(MembroEquipe.objects.count(), 37)
        igor = MembroEquipe.objects.get(nome='Igor Mattos dos Santos Varejao')
        self.assertEqual(igor.foto.name, 'equipe/5.jpg')
        self.assertEqual(igor.bio, 'bio 5')
        self.assertEqual(igor.grupo, MembroEquipe.EX_INTEGRANTE)
        ana = MembroEquipe.objects.get(nome='Ana Maria Ribeiro de Jesus')
        self.assertEqual((ana.foto.name, ana.ordem), ('equipe/0.jpg', 0))
        matheus = MembroEquipe.objects.get(nome='Matheus Lima Jardim')
        self.assertEqual(matheus.foto.name, 'equipe/3.jpg')
        self.assertEqual(
            MembroEquipe.objects.filter(grupo=MembroEquipe.INTEGRANTE).count(), 14
        )

        # Rodar de novo não duplica.
        call_command('sincronizar_equipe', stdout=StringIO())
        self.assertEqual(MembroEquipe.objects.count(), 37)



@override_settings(SITE_RESTRITO=True)
class LancamentoRestritoTests(BaseWeb):
    """Lançamento restrito (config/restrito.py): o público vê os verbetes, o
    blog e as páginas informativas; o resto fica só para a equipe."""

    FECHADAS = ('web:extrator', 'web:enviar', 'web:meus_envios', 'web:perfil', 'account_signup')

    def test_publico_ve_verbetes_e_paginas_sem_links_fechados(self):
        verbete = criar_verbete(self.autor, 'Biscoitar')
        for url in (reverse('web:inicio'), reverse('web:verbete', args=[verbete.pk]),
                    reverse('web:o_que_e_neologismo'), reverse('web:sobre'), reverse('blog:lista')):
            with self.subTest(url=url):
                resposta = self.client.get(url)
                self.assertEqual(resposta.status_code, 200)
                for nome in self.FECHADAS:
                    self.assertNotContains(resposta, f'href="{reverse(nome)}"')
                self.assertNotContains(resposta, 'Cadastrar-se')
        self.assertNotContains(self.client.get(reverse('web:inicio')), f'action="{reverse("web:curtir", args=[verbete.pk])}"')

    def test_publico_nao_abre_as_funcoes_fechadas(self):
        for nome in self.FECHADAS:
            with self.subTest(nome=nome):
                resposta = self.client.get(reverse(nome))
                self.assertEqual(resposta.status_code, 403)
                self.assertContains(resposta, 'ainda não está aberta ao público', status_code=403)

    def test_conta_comum_nao_curte_nem_comenta_nem_usa_o_extrator(self):
        verbete = criar_verbete(self.autor, 'Biscoitar')
        self.client.force_login(self.autor)
        for metodo, url in (
            ('get', reverse('web:extrator')),
            ('post', reverse('web:curtir', args=[verbete.pk])),
            ('post', reverse('blog:curtir', args=['um-post'])),
            ('post', reverse('blog:comentar', args=['um-post'])),
            ('post', reverse('web:enviar')),
        ):
            with self.subTest(url=url):
                self.assertEqual(getattr(self.client, metodo)(url).status_code, 403)
        self.assertFalse(verbete.likes.exists())

    def test_equipe_usa_tudo(self):
        self.client.force_login(self.equipe)
        for nome in ('web:extrator', 'web:enviar', 'web:perfil'):
            with self.subTest(nome=nome):
                self.assertEqual(self.client.get(reverse(nome)).status_code, 200)
        self.assertContains(self.client.get(reverse('web:inicio')), f'href="{reverse("web:extrator")}"')

    def test_login_da_equipe_continua_no_ar_sem_cadastro(self):
        resposta = self.client.get(reverse('account_login'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Acesso da equipe do projeto.')
        self.assertNotContains(resposta, 'Cadastre-se')

        resposta = self.client.post(reverse('account_login'), {'login': 'moderadora', 'password': SENHA})
        self.assertNotEqual(resposta.status_code, 403)

    def test_cadastro_fechado_tambem_no_adaptador(self):
        from django.test import RequestFactory

        from usuario.adaptadores import ContaAdapter, ContaSocialAdapter

        request = RequestFactory().get('/')
        self.assertFalse(ContaAdapter(request).is_open_for_signup(request))
        self.assertFalse(ContaSocialAdapter(request).is_open_for_signup(request, None))

    def test_api_fechada_ao_publico_e_aberta_a_equipe_por_token(self):
        from rest_framework.authtoken.models import Token

        resposta = self.client.post('/api/cadastro/', {'username': 'nova'})
        self.assertEqual(resposta.status_code, 403)
        self.assertIn('ainda não está aberta', resposta.json()['detail'])

        comum = Token.objects.create(user=self.autor)
        resposta = self.client.post('/api/extrator/', {'texto': 'teste'},
                                    HTTP_AUTHORIZATION=f'Token {comum.key}')
        self.assertEqual(resposta.status_code, 403)

        da_equipe = Token.objects.create(user=self.equipe)
        resposta = self.client.get('/api/neologismos/meus/', HTTP_AUTHORIZATION=f'Token {da_equipe.key}')
        self.assertEqual(resposta.status_code, 200)

    def test_leitura_da_api_continua_publica(self):
        criar_verbete(self.autor, 'Biscoitar')
        self.assertEqual(self.client.get('/api/neologismos/').status_code, 200)

    def test_aviso_de_privacidade_e_licenca_no_lugar_dos_rascunhos(self):
        resposta = self.client.get(reverse('web:privacidade'))
        self.assertContains(resposta, 'Aviso de privacidade')
        self.assertNotContains(resposta, 'Política de Privacidade')
        self.assertContains(resposta, 'CC BY 4.0')
        self.assertNotContains(resposta, f'href="{reverse("web:termos")}"')

        self.assertEqual(self.client.get(reverse('web:termos')).status_code, 404)
        self.assertNotContains(self.client.get(reverse('web:sitemap')), reverse('web:termos'))

        # Os textos legais são os mesmos para a equipe.
        self.client.force_login(self.equipe)
        self.assertContains(self.client.get(reverse('web:inicio')), 'Aviso de privacidade')

    @override_settings(SITE_RESTRITO=False)
    def test_desligado_abre_tudo(self):
        self.assertEqual(self.client.get(reverse('account_signup')).status_code, 200)
        self.assertContains(self.client.get(reverse('web:inicio')), 'Cadastrar-se')
        self.assertContains(self.client.get(reverse('web:privacidade')), 'Política de Privacidade')
        self.assertEqual(self.client.get(reverse('web:termos')).status_code, 200)


class ReferenciasIniciaisTests(TestCase):
    """As obras que vêm das migrações ficam na bibliografia, sem Saussure (0006)."""

    def test_saussure_saiu_e_o_resto_e_bibliografia(self):
        from .models import Referencia

        self.assertTrue(Referencia.objects.exists())
        self.assertFalse(Referencia.objects.filter(autoria__istartswith='SAUSSURE').exists())
        self.assertFalse(Referencia.objects.exclude(lista=Referencia.BIBLIOGRAFIA).exists())
