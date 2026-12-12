from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from neologismo.models import Neologismo
from web.limites import LIMITES

from . import fila
from .analise import (
    MAX_CARACTERES,
    analisar,
    blocos,
    formas_para_conferir,
    limpar_texto,
    separar_coladas,
)
from .classificador import classificador
from .exportacao import _seguro, gerar_csv
from .models import (
    AnaliseArquivo,
    FichaPessoal,
    PalavraAtestada,
    PalavraDescartada,
    PalavraIgnorada,
    PalavraLexico,
    PalavraVolp,
)

Usuario = get_user_model()
BOM = '﻿'
SENHA = 'SenhaBemForte123'

# Léxico mínimo: as palavras comuns do texto de teste (o real tem 480 mil).
LEXICO = [
    'a', 'o', 'conversa', 'conversas', 'preocupar', 'preocupa', 'linguista', 'linguistas',
    'tarde', 'passar', 'chefe', 'escrita', 'virar', 'tema', 'governo', 'anunciar',
    'medida', 'medidas', 'influenciador', 'influenciadores', 'falar', 'público', 'precoce',
    'dizer', 'ir', 'fazer', 'amanhã', 'casal', 'famoso', 'mania', 'jovem', 'jovens',
    'ecológico', 'luto', 'mundo', 'dividir', 'país', 'batista',
]
TEXTO = (
    'A emojificação das conversas preocupa linguistas. Maria passou a tarde no Instagram '
    'enquanto o João, em Vitória, tankava o chefe. A chatgptização da escrita virou tema. '
    'Os influenciadores falaram em desinfluenciar o público e em adultização precoce. '
    'Ela disse que ia fazê-lo amanhã às 9h30, com 25 casais famosos.'
)


class FormasTests(TestCase):
    def test_pronome_encliticos_e_trema(self):
        self.assertIn('fazer', formas_para_conferir('fazê-lo', 'fazê-lo'))
        self.assertIn('vender', formas_para_conferir('vendê-los', 'vendê-los'))
        self.assertIn('linguista', formas_para_conferir('lingüista', 'lingüista'))

    def test_grafia_anterior_ao_acordo(self):
        self.assertIn('idéias', formas_para_conferir('ideias', 'ideia'))
        self.assertIn('vôos', formas_para_conferir('voos', 'voo'))
        self.assertIn('heróicos', formas_para_conferir('heroicos', 'heroico'))
        self.assertIn('antiinflamatório', formas_para_conferir('anti-inflamatório', 'anti-inflamatório'))
        self.assertIn('crêem', formas_para_conferir('creem', 'crer'))


class ClassificadorTests(TestCase):
    def test_sugere_processo_com_confianca(self):
        sugestoes = classificador.sugerir(['microcefalia', 'hipermercado'])

        self.assertEqual(len(sugestoes), 2)
        for processo, confianca in sugestoes:
            self.assertTrue(processo)
            self.assertGreater(confianca, 0)
            self.assertLessEqual(confianca, 1)
        self.assertEqual(sugestoes[0][0], 'composição neoclássica')

    def test_sufixo_ismo_e_derivacao_sufixal(self):
        for processo, confianca in classificador.sugerir(['bolsonarismo', 'lulista']):
            self.assertEqual(processo, 'derivação sufixal')
            self.assertGreaterEqual(confianca, 0.9)


class AnaliseTests(TestCase):
    def setUp(self):
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)

    def test_encontra_neologismos_e_ignora_o_resto(self):
        resultado = analisar(TEXTO)
        palavras = {c.palavra for c in resultado.candidatos}

        self.assertTrue({'emojificação', 'chatgptização', 'desinfluenciar', 'adultização', 'tankava'} <= palavras)
        # Nomes próprios, números, horas e palavras do léxico ficam de fora.
        self.assertFalse(palavras & {'maria', 'instagram', 'joão', 'vitória', '9h30', '25',
                                     'conversas', 'linguistas', 'fazê-lo'})

    def test_derivado_de_nome_com_maiuscula(self):
        texto = 'O Bolsonarismo e o lulismo dividem o país, disse Mariana Batista.'

        palavras = {c.palavra for c in analisar(texto).candidatos}

        self.assertTrue({'bolsonarismo', 'lulismo'} <= palavras)
        self.assertFalse(palavras & {'mariana', 'batista'})

    def test_marca_os_candidatos_no_texto(self):
        resultado = analisar(TEXTO)
        marcados = {chave for _, chave in resultado.trechos if chave}
        texto_refeito = ''.join(trecho for trecho, _ in resultado.trechos)

        self.assertIn('emojificação', marcados)
        self.assertEqual(texto_refeito, TEXTO)

    def test_palavra_ignorada_some(self):
        PalavraIgnorada.objects.create(palavra='tankava')

        palavras = {c.palavra for c in analisar(TEXTO).candidatos}

        self.assertNotIn('tankava', palavras)

    def test_indica_o_que_ja_esta_no_banco(self):
        autor = Usuario.objects.create_user('autora', password=SENHA)
        existente = Neologismo.objects.create(
            titulo='Emojificação', definicao='Uso crescente de emojis na escrita.',
            classe_gramatical='Substantivo', autor=autor, status=Neologismo.APROVADO,
        )

        candidatos = {c.palavra: c for c in analisar(TEXTO).candidatos}

        self.assertEqual(candidatos['emojificação'].registrado, existente)
        self.assertIsNone(candidatos['chatgptização'].registrado)

    def test_volp_informa_sem_filtrar(self):
        PalavraVolp.objects.create(palavra='adultização')

        candidatos = {c.palavra: c for c in analisar(TEXTO).candidatos}

        self.assertTrue(candidatos['adultização'].no_volp)
        self.assertFalse(candidatos['chatgptização'].no_volp)
        self.assertIn('no_volp', gerar_csv(analisar(TEXTO, com_trechos=False)))

    def test_atestacao_rara_no_corpus_informa_sem_filtrar(self):
        PalavraAtestada.objects.create(palavra='tankava', ocorrencias=2, primeiro_ano=2016)

        candidatos = {c.palavra: c for c in analisar(TEXTO).candidatos}

        self.assertEqual(candidatos['tankava'].atestacao.ocorrencias, 2)
        self.assertIsNone(candidatos['chatgptização'].atestacao)
        linha = next(li for li in gerar_csv(analisar(TEXTO, com_trechos=False)).splitlines()
                     if li.startswith('tankava;'))
        self.assertIn(';2;2016;', linha)

    def test_palavras_coladas_sao_separadas(self):
        texto = 'Quando: 26 de abrilDa badalada saiu a emojificação. Ele comprou um iPhone.'

        resultado = analisar(texto)
        palavras = {c.palavra for c in resultado.candidatos}

        self.assertNotIn('abrilda', palavras)
        self.assertIn('emojificação', palavras)
        # Na tela, o texto continua exatamente como foi colado.
        self.assertEqual(''.join(trecho for trecho, _ in resultado.trechos), texto)

    def test_descarte_pessoal_vale_so_para_o_dono(self):
        leitora = Usuario.objects.create_user('leitora', password=SENHA)
        outra = Usuario.objects.create_user('outra', password=SENHA)
        PalavraDescartada.objects.create(usuario=leitora, palavra='tankava')

        self.assertNotIn('tankava', {c.palavra for c in analisar(TEXTO, usuario=leitora).candidatos})
        self.assertIn('tankava', {c.palavra for c in analisar(TEXTO, usuario=outra).candidatos})
        self.assertIn('tankava', {c.palavra for c in analisar(TEXTO).candidatos})

    def test_texto_longo_em_blocos_guarda_todas_as_frases(self):
        texto = '\n'.join([TEXTO] * 200)  # ≈ 60 mil caracteres, 3+ blocos

        resultado = analisar(texto, limite=len(texto), com_trechos=False)
        candidato = next(c for c in resultado.candidatos if c.palavra == 'emojificação')

        self.assertEqual(candidato.ocorrencias, 200)
        self.assertEqual(len(candidato.frases), 1)  # a mesma frase, sem repetir
        self.assertEqual(resultado.trechos, [])


class BlocosTests(SimpleTestCase):
    def test_refaz_o_texto_e_respeita_o_tamanho(self):
        texto = ('Uma frase qualquer. ' * 30 + '\n') * 40
        partes = list(blocos(texto, tamanho=1000))

        self.assertEqual(''.join(partes), texto)
        self.assertTrue(all(len(p) <= 1000 for p in partes))
        # Corta na quebra de linha, não no meio da frase.
        self.assertTrue(all(p.endswith('\n') for p in partes[:-1]))

    def test_texto_sem_espaco_corta_no_limite(self):
        partes = list(blocos('x' * 2500, tamanho=1000))
        self.assertEqual([len(p) for p in partes], [1000, 1000, 500])


class ColagemTests(SimpleTestCase):
    def test_separa_na_maiuscula_interna(self):
        texto, inseridos = separar_coladas('de abrilDa badalada, calorAngiologista alerta')

        self.assertEqual(texto, 'de abril Da badalada, calor Angiologista alerta')
        self.assertEqual([texto[i] for i in inseridos], [' ', ' '])

    def test_grafias_de_marca_ficam_como_estao(self):
        for texto in ('um iPhone novo', 'os eSports', 'o YouTube', 'o McDonald', 'sem nada'):
            self.assertEqual(separar_coladas(texto), (texto, []))


class ExportacaoTests(TestCase):
    def setUp(self):
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)

    def test_csv_no_formato_do_detector_antigo(self):
        conteudo = gerar_csv(analisar(TEXTO, com_trechos=False))
        linhas = conteudo.lstrip(BOM).splitlines()

        self.assertTrue(conteudo.startswith(BOM))
        self.assertEqual(linhas[0].split(';')[:4], ['neologismo', 'lema', 'classe_gramatical', 'ocorrencias'])
        self.assertNotIn('processo', linhas[0])  # classificador fora até ser revisto
        linha = next(li for li in linhas if li.startswith('emojificação;'))
        self.assertIn('A <emojificação> das conversas', linha)

    def test_celula_que_parece_formula_e_neutralizada(self):
        self.assertEqual(_seguro('=HYPERLINK("x")'), "'=HYPERLINK(\"x\")")
        self.assertEqual(_seguro('normal'), 'normal')


class ExtratorTests(TestCase):
    def setUp(self):
        cache.clear()
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)
        self.moderadora = Usuario.objects.create_user('moderadora', password=SENHA, is_staff=True)
        self.leitora = Usuario.objects.create_user('leitora', email='leitora@exemplo.com', password=SENHA)

    def test_visitante_ve_convite_para_entrar(self):
        resposta = self.client.get(reverse('web:extrator'))
        self.assertContains(resposta, 'Entre para usar o extrator')
        # A origem do filtro fica visível para todos, com a atribuição da licença.
        self.assertContains(resposta, 'Como o extrator funciona')
        self.assertContains(resposta, 'CC BY 4.0')
        self.assertContains(resposta, '10.14393/DLv19a2025-50')
        self.assertContains(resposta, 'arXiv:<a href="https://arxiv.org/abs/2303.16098"')

        resposta = self.client.post(reverse('web:extrator'), {'texto': TEXTO})
        self.assertRedirects(resposta, f"{reverse('account_login')}?next={reverse('web:extrator')}",
                             fetch_redirect_response=False)

    def test_usuario_comum_analisa_e_baixa_csv(self):
        self.client.login(username='leitora', password=SENHA)

        resposta = self.client.post(reverse('web:extrator'), {'texto': TEXTO}, follow=True)
        self.assertContains(resposta, 'chatgptização')
        self.assertContains(resposta, '<mark class="detector__marca"', html=False)
        self.assertNotContains(resposta, '>Registrar<', html=False)

        planilha = self.client.get(reverse('web:extrator_csv'))
        self.assertEqual(planilha['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('chatgptização', planilha.content.decode('utf-8'))

    def test_usuario_comum_descarta_so_para_si(self):
        self.client.login(username='leitora', password=SENHA)
        self.client.post(reverse('web:extrator'), {'texto': TEXTO})

        self.client.post(reverse('web:extrator_descartar'), {'palavra': 'tankava'})

        self.assertTrue(PalavraDescartada.objects.filter(usuario=self.leitora, palavra='tankava').exists())
        self.assertFalse(PalavraIgnorada.objects.filter(palavra='tankava').exists())
        resposta = self.client.get(reverse('web:extrator') + '?resultado=1')
        self.assertNotIn('tankava', {c.palavra for c in resposta.context['resultado'].candidatos})

    def test_restaurar_descarte_pessoal(self):
        descarte = PalavraDescartada.objects.create(usuario=self.leitora, palavra='tankava')
        de_outra = PalavraDescartada.objects.create(usuario=self.moderadora, palavra='tankava')
        self.client.login(username='leitora', password=SENHA)

        url_alheia = reverse('web:extrator_descartada_restaurar', args=[de_outra.pk])
        self.assertEqual(self.client.post(url_alheia).status_code, 404)
        self.client.post(reverse('web:extrator_descartada_restaurar', args=[descarte.pk]))

        self.assertFalse(PalavraDescartada.objects.filter(pk=descarte.pk).exists())

    def test_equipe_descarta_para_todos(self):
        self.client.login(username='moderadora', password=SENHA)
        self.client.post(reverse('web:extrator'), {'texto': TEXTO})

        self.client.post(reverse('web:extrator_descartar'), {'palavra': 'tankava'})

        ignorada = PalavraIgnorada.objects.get(palavra='tankava')
        self.assertEqual(ignorada.marcada_por, self.moderadora)
        self.assertEqual(ignorada.origem, PalavraIgnorada.EQUIPE)

    def test_enviar_arquivo_entra_na_fila(self):
        self.client.login(username='leitora', password=SENHA)
        arquivo = SimpleUploadedFile('noticia.txt', TEXTO.encode('cp1252', errors='ignore'))

        resposta = self.client.post(reverse('web:extrator_arquivo'), {'arquivo': arquivo})

        self.assertRedirects(resposta, reverse('web:minhas_analises'))
        analise = AnaliseArquivo.objects.get()
        self.assertEqual(analise.usuario, self.leitora)
        self.assertEqual(analise.situacao, AnaliseArquivo.PENDENTE)
        self.assertIn('emojificação', analise.texto)  # cp1252 decodificado

    def test_arquivo_invalido_e_recusado(self):
        self.client.login(username='leitora', password=SENHA)
        for nome, conteudo in (('planilha.csv', b'a;b'), ('vazio.txt', b'   '),
                               ('grande.txt', b'palavra ' * 40_000)):
            self.client.post(reverse('web:extrator_arquivo'),
                             {'arquivo': SimpleUploadedFile(nome, conteudo)})
        self.assertFalse(AnaliseArquivo.objects.exists())

    def test_limite_de_arquivos_na_fila(self):
        for i in range(fila.MAX_NA_FILA_POR_USUARIO):
            AnaliseArquivo.objects.create(usuario=self.leitora, nome_arquivo=f'{i}.txt', texto='x')
        self.client.login(username='leitora', password=SENHA)

        self.client.post(reverse('web:extrator_arquivo'),
                         {'arquivo': SimpleUploadedFile('mais.txt', b'texto')})

        self.assertEqual(AnaliseArquivo.objects.count(), fila.MAX_NA_FILA_POR_USUARIO)

    def test_so_o_dono_baixa_a_analise(self):
        analise = AnaliseArquivo.objects.create(
            usuario=self.leitora, nome_arquivo='noticia.txt',
            situacao=AnaliseArquivo.CONCLUIDA, csv=BOM + 'neologismo\r\n',
        )
        self.client.login(username='moderadora', password=SENHA)
        self.assertEqual(self.client.get(reverse('web:analise_baixar', args=[analise.pk])).status_code, 404)

        self.client.login(username='leitora', password=SENHA)
        resposta = self.client.get(reverse('web:analise_baixar', args=[analise.pk]))
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('neologismos_noticia.csv', resposta['Content-Disposition'])


class FilaTests(TestCase):
    def setUp(self):
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)
        self.leitora = Usuario.objects.create_user('leitora', email='leitora@exemplo.com', password=SENHA)

    def test_processa_gera_csv_apaga_texto_e_avisa(self):
        PalavraDescartada.objects.create(usuario=self.leitora, palavra='tankava')
        analise = AnaliseArquivo.objects.create(usuario=self.leitora, nome_arquivo='noticia.txt', texto=TEXTO)

        self.assertEqual(fila.processar_fila(), 1)

        analise.refresh_from_db()
        self.assertEqual(analise.situacao, AnaliseArquivo.CONCLUIDA)
        self.assertEqual(analise.texto, '')
        self.assertIn('chatgptização', analise.csv)
        self.assertNotIn('tankava', analise.csv)  # descarte pessoal da dona
        self.assertGreater(analise.total_candidatos, 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['leitora@exemplo.com'])
        self.assertIn('/extrator/analises', mail.outbox[0].body)

    def test_interrompida_volta_para_a_fila_e_desiste_depois(self):
        analise = AnaliseArquivo.objects.create(
            usuario=self.leitora, nome_arquivo='pesado.txt', texto=TEXTO,
            situacao=AnaliseArquivo.PROCESSANDO, tentativas=fila.MAX_TENTATIVAS,
        )

        self.assertEqual(fila.reabrir_interrompidas(), 1)
        fila.processar_fila()

        analise.refresh_from_db()
        self.assertEqual(analise.situacao, AnaliseArquivo.ERRO)
        self.assertEqual(analise.texto, '')

    def test_apaga_as_vencidas(self):
        velha = AnaliseArquivo.objects.create(usuario=self.leitora, nome_arquivo='velha.txt')
        AnaliseArquivo.objects.filter(pk=velha.pk).update(
            criada_em=timezone.now() - timedelta(days=fila.DIAS_GUARDADA + 1),
        )
        AnaliseArquivo.objects.create(usuario=self.leitora, nome_arquivo='nova.txt')

        self.assertEqual(fila.apagar_vencidas(), 1)
        nomes = list(AnaliseArquivo.objects.values_list('nome_arquivo', flat=True))
        self.assertEqual(nomes, ['nova.txt'])


class PainelDetectorTests(TestCase):
    def setUp(self):
        cache.clear()
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)
        self.moderadora = Usuario.objects.create_user('moderadora', password=SENHA, is_staff=True)
        self.leitoras = [Usuario.objects.create_user(f'leitora{i}', password=SENHA) for i in range(3)]

    def test_so_a_equipe_usa(self):
        self.client.login(username='leitora0', password=SENHA)
        self.assertEqual(self.client.get(reverse('web:painel_detector')).status_code, 403)

    def test_sugestao_aparece_com_descartes_de_varios_usuarios(self):
        for leitora in self.leitoras:
            PalavraDescartada.objects.create(usuario=leitora, palavra='tankava')
        PalavraDescartada.objects.create(usuario=self.leitoras[0], palavra='sozinha')
        self.client.login(username='moderadora', password=SENHA)

        resposta = self.client.get(reverse('web:painel_detector'))

        self.assertEqual([s['palavra'] for s in resposta.context['sugestoes']], ['tankava'])

    def test_confirmar_sugestao(self):
        self.client.login(username='moderadora', password=SENHA)

        self.client.post(reverse('web:painel_detector_ignorar'), {'palavra': 'tankava'})

        ignorada = PalavraIgnorada.objects.get(palavra='tankava')
        self.assertEqual(ignorada.origem, PalavraIgnorada.SUGESTAO)
        self.assertEqual(ignorada.marcada_por, self.moderadora)

    def test_manter_sugestao_tira_da_lista_de_sugestoes(self):
        for leitora in self.leitoras:
            PalavraDescartada.objects.create(usuario=leitora, palavra='tankava')
        self.client.login(username='moderadora', password=SENHA)

        self.client.post(reverse('web:painel_detector_manter'), {'palavra': 'tankava'})

        self.assertEqual(list(self.client.get(reverse('web:painel_detector')).context['sugestoes']), [])
        # Os descartes pessoais continuam valendo para quem os fez.
        self.assertEqual(PalavraDescartada.objects.filter(palavra='tankava').count(), 3)

    def test_restaurar_palavra_da_lista_geral(self):
        ignorada = PalavraIgnorada.objects.create(palavra='tankava', marcada_por=self.moderadora)
        self.client.login(username='moderadora', password=SENHA)

        self.client.post(reverse('web:painel_detector_restaurar', args=[ignorada.pk]))

        self.assertFalse(PalavraIgnorada.objects.filter(pk=ignorada.pk).exists())

    VERBETE = {
        'titulo': 'chatgptização', 'classe_gramatical': 'Substantivo',
        'tipologia': 'derivação sufixal', 'definicao': 'Uso do ChatGPT na produção de textos.',
        'contexto_uso': '', 'elaborado_por': '', 'tags': '',
        'citacao': 'A chatgptização da escrita virou tema.', 'fonte': 'Jornal X',
    }

    def test_moderador_envia_para_validacao_mesmo_pedindo_publicacao(self):
        self.client.login(username='moderadora', password=SENHA)

        pagina = self.client.get(reverse('web:painel_detector_registrar'))
        self.assertContains(pagina, 'Enviar para validação')
        self.assertNotContains(pagina, 'Publicar no Neoscópio')

        # Mesmo forjando o botão de publicar, o verbete fica pendente.
        self.client.post(reverse('web:painel_detector_registrar'), {**self.VERBETE, 'aprovar': '1'})

        novo = Neologismo.objects.get(titulo='chatgptização')
        self.assertEqual(novo.status, Neologismo.PENDENTE)
        self.assertEqual(novo.autor, self.moderadora)
        self.assertEqual(novo.contextos.get().fonte, 'Jornal X')

    def test_administrador_publica_direto(self):
        Usuario.objects.create_user('professora', password=SENHA, is_admin=True)
        self.client.login(username='professora', password=SENHA)

        self.assertContains(self.client.get(reverse('web:painel_detector_registrar')),
                            'Publicar no Neoscópio')
        self.client.post(reverse('web:painel_detector_registrar'), {**self.VERBETE, 'aprovar': '1'})

        self.assertEqual(Neologismo.objects.get(titulo='chatgptização').status, Neologismo.APROVADO)


    def test_elaborado_por_vem_preenchido_com_quem_esta_logado(self):
        """Issue #49: nome do perfil, ou o nome de usuário se não houver."""
        self.client.login(username='moderadora', password=SENHA)
        form = self.client.get(reverse('web:painel_detector_registrar')).context['form']
        self.assertEqual(form['elaborado_por'].value(), 'moderadora')

        self.moderadora.first_name, self.moderadora.last_name = 'Ana', 'Ribeiro'
        self.moderadora.save()
        form = self.client.get(reverse('web:painel_detector_registrar')).context['form']
        self.assertEqual(form['elaborado_por'].value(), 'Ana Ribeiro')

    def test_elaborado_por_editado_prevalece(self):
        self.client.login(username='moderadora', password=SENHA)

        self.client.post(
            reverse('web:painel_detector_registrar'), {**self.VERBETE, 'elaborado_por': 'Equipe UFGD'},
        )

        self.assertEqual(Neologismo.objects.get(titulo='chatgptização').elaborado_por, 'Equipe UFGD')
    def test_registro_pela_equipe_dispensa_definicao(self):
        """Issue #50: a equipe registra a partir do extrator sem definição."""
        self.client.login(username='moderadora', password=SENHA)

        resposta = self.client.post(
            reverse('web:painel_detector_registrar'), {**self.VERBETE, 'definicao': ''},
        )

        self.assertEqual(resposta.status_code, 302)
        novo = Neologismo.objects.get(titulo='chatgptização')
        self.assertEqual(novo.definicao, '')
        self.assertFalse(novo.tem_definicao)

    def test_definicao_informada_ainda_segue_o_minimo(self):
        self.client.login(username='moderadora', password=SENHA)

        resposta = self.client.post(
            reverse('web:painel_detector_registrar'), {**self.VERBETE, 'definicao': 'curta'},
        )

        self.assertContains(resposta, 'ao menos 10 caracteres')
        self.assertFalse(Neologismo.objects.exists())

class FichasTests(TestCase):
    def setUp(self):
        cache.clear()
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)
        self.leitora = Usuario.objects.create_user('leitora', password=SENHA)
        self.outra = Usuario.objects.create_user('outra', password=SENHA)
        Usuario.objects.create_user('moderadora', password=SENHA, is_staff=True)

    def test_botao_de_cada_papel_no_extrator(self):
        self.client.login(username='leitora', password=SENHA)
        resposta = self.client.post(reverse('web:extrator'), {'texto': TEXTO}, follow=True)
        self.assertContains(resposta, 'Guardar na minha lista')
        self.assertNotContains(resposta, 'Registrar no Neoscópio')

        self.client.login(username='moderadora', password=SENHA)
        resposta = self.client.post(reverse('web:extrator'), {'texto': TEXTO}, follow=True)
        self.assertContains(resposta, 'Registrar no Neoscópio')
        self.assertNotContains(resposta, 'Guardar na minha lista')

    def test_guardar_candidato_na_lista_pessoal(self):
        self.client.login(username='leitora', password=SENHA)
        url = reverse('web:ficha_nova') + '?palavra=tankava&classe=Verbo&frase=Ele+tankava+o+chefe.'
        self.assertContains(self.client.get(url), 'value="tankava"')

        self.client.post(url, {
            'palavra': 'tankava', 'classe_gramatical': 'Verbo', 'processo_formacao': 'empréstimo',
            'definicao': 'Aguentar.', 'abonacao': 'Ele tankava o chefe.', 'fonte': 'Jornal X',
        })

        ficha = FichaPessoal.objects.get()
        self.assertEqual((ficha.usuario, ficha.palavra), (self.leitora, 'tankava'))
        self.assertFalse(Neologismo.objects.exists())  # nada vai para o banco do projeto
        planilha = self.client.get(reverse('web:fichas_csv')).content.decode('utf-8')
        self.assertIn('tankava;Verbo;empréstimo;Aguentar.;Ele tankava o chefe.;Jornal X', planilha)

    def test_ficha_alheia_e_inacessivel(self):
        ficha = FichaPessoal.objects.create(usuario=self.outra, palavra='segredo')
        self.client.login(username='leitora', password=SENHA)

        self.assertEqual(self.client.get(reverse('web:ficha', args=[ficha.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('web:ficha_remover', args=[ficha.pk])).status_code, 404)
        self.assertNotIn('segredo', self.client.get(reverse('web:fichas_csv')).content.decode('utf-8'))
        self.assertTrue(FichaPessoal.objects.filter(pk=ficha.pk).exists())

    def test_conteudo_malicioso_nao_executa(self):
        FichaPessoal.objects.create(
            usuario=self.leitora, palavra='<script>alert(1)</script>',
            definicao='=HYPERLINK("http://exemplo.com","clique")',
        )
        self.client.login(username='leitora', password=SENHA)

        pagina = self.client.get(reverse('web:fichas'))
        self.assertNotContains(pagina, '<script>alert(1)</script>', html=False)
        self.assertContains(pagina, '&lt;script&gt;alert(1)&lt;/script&gt;', html=False)
        planilha = self.client.get(reverse('web:fichas_csv')).content.decode('utf-8')
        self.assertIn("'=HYPERLINK", planilha)  # a planilha não lê como fórmula

    def test_teto_de_fichas(self):
        from web import extrator
        self.client.login(username='leitora', password=SENHA)
        FichaPessoal.objects.bulk_create(
            FichaPessoal(usuario=self.leitora, palavra=f'p{i}') for i in range(3)
        )
        from unittest import mock
        with mock.patch.object(extrator, 'MAX_FICHAS_POR_USUARIO', 3):
            self.client.post(reverse('web:ficha_nova'), {'palavra': 'mais uma'})
        self.assertEqual(FichaPessoal.objects.filter(usuario=self.leitora).count(), 3)


class ImportarLexicoTests(TestCase):
    """Carga das listas com arquivos pequenos no lugar dos reais."""

    def setUp(self):
        import gzip
        import tempfile
        from pathlib import Path

        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.pasta, ignore_errors=True))
        with gzip.open(self.pasta / 'ime-usp.txt.gz', 'wt', encoding='utf-8') as f:
            f.write('casa\nlingüiça\n')
        with gzip.open(self.pasta / 'volp.txt.gz', 'wt', encoding='utf-8') as f:
            f.write('deepfake\n')
        with gzip.open(self.pasta / 'corpus-exclusao.tsv.gz', 'wt', encoding='utf-8') as f:
            f.write('palavra\tocorrencias\tprimeiro_ano\n'
                    'casa\t900\t2007\nbolsonarismo\t40\t2018\nagroboy\t1\t2016\naerococa\t2\t2019\n')
        # 150 milhões de palavras: limiar de 3 ocorrências (0,02 por milhão).
        (self.pasta / 'corpus-exclusao-fontes.tsv').write_text(
            'fonte\tano\tpalavras\nVEJA\t2015\t100000000\nTERRA\t2016\t50000000\n',
            encoding='utf-8',
        )

    def _importar(self, *args):
        from io import StringIO
        from unittest import mock

        from django.core.management import call_command

        with mock.patch('detector.management.commands.importar_lexico.DADOS', self.pasta):
            call_command('importar_lexico', *args, stdout=StringIO())

    def test_limite_separa_filtro_de_atestacao(self):
        self._importar()

        filtro = set(PalavraLexico.objects.values_list('palavra', flat=True))
        self.assertEqual(filtro, {'casa', 'lingüiça', 'linguiça', 'bolsonarismo'})
        atestadas = {a.palavra: (a.ocorrencias, a.primeiro_ano) for a in PalavraAtestada.objects.all()}
        self.assertEqual(atestadas, {'agroboy': (1, 2016), 'aerococa': (2, 2019)})
        self.assertEqual(list(PalavraVolp.objects.values_list('palavra', flat=True)), ['deepfake'])

    def test_limiar_proporcional_ao_tamanho_do_corpus(self):
        from detector.limiar import minimo_do_corpus, minimo_ocorrencias

        self.assertEqual(minimo_do_corpus(self.pasta), 3)
        self.assertEqual(minimo_ocorrencias(168_485_934), 3)
        self.assertEqual(minimo_ocorrencias(1_303_752_140), 26)
        self.assertEqual(minimo_ocorrencias(1_000), 1)

    def test_soma_as_formas_com_e_sem_trema(self):
        import gzip

        with gzip.open(self.pasta / 'corpus-exclusao.tsv.gz', 'wt', encoding='utf-8') as f:
            f.write('palavra\tocorrencias\tprimeiro_ano\n'
                    'sagüi\t2\t2010\nsagui\t1\t2019\nagroboy\t1\t2016\n')
        self._importar()

        self.assertTrue(PalavraLexico.objects.filter(palavra='sagui').exists())
        self.assertEqual(PalavraAtestada.objects.get(palavra='agroboy').ocorrencias, 1)
        self.assertFalse(PalavraAtestada.objects.filter(palavra='sagui').exists())
        self.assertEqual(PalavraAtestada.objects.get(palavra='sagüi').primeiro_ano, 2010)

    def test_se_vazio_recarrega_quando_a_lista_muda(self):
        PalavraLexico.objects.create(palavra='palavra-do-lexico-antigo')

        self._importar('--se-vazio')

        self.assertFalse(PalavraLexico.objects.filter(palavra='palavra-do-lexico-antigo').exists())
        self.assertTrue(PalavraLexico.objects.filter(palavra='bolsonarismo').exists())

    def test_sem_arquivo_do_volp_mantem_a_tabela(self):
        # O volp.txt.gz não fica no repositório: sem ele, a carga segue com as
        # outras listas e não apaga o VOLP que já está no banco.
        (self.pasta / 'volp.txt.gz').unlink()
        PalavraVolp.objects.create(palavra='criptoativo')

        self._importar('--se-vazio')

        self.assertTrue(PalavraLexico.objects.filter(palavra='bolsonarismo').exists())
        self.assertEqual(list(PalavraVolp.objects.values_list('palavra', flat=True)), ['criptoativo'])


class LimparCorpusTests(SimpleTestCase):
    """Limpeza do córpus local, com uma árvore EXC/NEO mínima."""

    def test_ano_e_site_vem_do_caminho(self):
        from .management.commands.limpar_corpus import ano_do_caminho, nome_do_site

        self.assertEqual(ano_do_caminho('NEO/ISTOE_N/news-DEZEMBRO-2023/1900-27_12_2023.txt'), 2023)
        self.assertEqual(ano_do_caminho('EXC/Veja_E/news-2014.txt'), 2014)
        self.assertIsNone(ano_do_caminho('EXC/lixo_extrator.txt'))
        self.assertEqual(nome_do_site('IstoE_E'), 'ISTOE')
        self.assertEqual(nome_do_site('ISTOE_N'), 'ISTOE')

    def test_normaliza_acentos_e_espacos(self):
        from .management.commands.limpar_corpus import normalizar

        self.assertEqual(normalizar('Bras­ília e  São Paulo '), 'Brasília e São Paulo')
        self.assertEqual(normalizar('notÃ­cia de cafÃ©'), 'notícia de café')

    def test_junta_linhas_recuadas(self):
        from .management.commands.limpar_corpus import paragrafos

        linhas = ['Os brasileiros estão mais otimistas com\n', '        relação ao emprego.\n',
                  '\n', 'Outro parágrafo.\n', '  Recuado, mas depois de ponto.\n']
        self.assertEqual(list(paragrafos(linhas)), [
            'Os brasileiros estão mais otimistas com relação ao emprego.',
            'Outro parágrafo.',
            'Recuado, mas depois de ponto.',
        ])

    def test_comando_remove_frases_repetidas_e_separa_por_ano(self):
        import tempfile
        from io import StringIO
        from pathlib import Path

        from django.core.management import call_command

        pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(pasta, ignore_errors=True))
        origem, destino = pasta / 'Portugues', pasta / 'limpo'
        (origem / 'EXC' / 'G1_E').mkdir(parents=True)
        (origem / 'NEO' / 'G1_N' / '2021').mkdir(parents=True)
        (origem / 'EXC' / 'G1_E' / '2019.txt').write_text(
            'O governo anunciou a medida ontem. Sim.\n', encoding='utf-8')
        (origem / 'NEO' / 'G1_N' / '2021' / 'jan-2021.txt').write_text(
            'O GOVERNO ANUNCIOU A MEDIDA ONTEM! Sim. A live bombou na internet.\n',
            encoding='utf-8')
        (origem / 'EXC' / 'lixo_extrator.txt').write_text('stellantis\n', encoding='utf-8')

        call_command('limpar_corpus', origem=str(origem), destino=str(destino), stdout=StringIO())

        self.assertEqual((destino / 'G1' / '2019.txt').read_text(encoding='utf-8'),
                         'O governo anunciou a medida ontem. Sim.\n')
        # A frase repetida sai (mesmo em caixa alta); a frase curta fica.
        self.assertEqual((destino / 'G1' / '2021.txt').read_text(encoding='utf-8'),
                         'Sim. A live bombou na internet.\n')
        relatorio = (destino / 'relatorio.tsv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(relatorio[1:], ['G1\t2019\t1\t7\t7', 'G1\t2021\t1\t12\t6'])


class CorpusLimpoTests(SimpleTestCase):
    """Lista de palavras e expressões a partir de um córpus limpo mínimo."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.pasta, ignore_errors=True))
        self.limpo = self.pasta / 'limpo'
        textos = {
            ('G1', 2018): 'O fim de semana foi tranquilo. A inteligência artificial avança.\n',
            ('G1', 2019): 'Outro fim de semana chuvoso.\n',
            ('G1', 2021): 'O home office cresceu. Mais home office, disse ele.\n',
            ('VEJA', 2022): 'Empresas adotam home office e inteligência artificial.\n'
                            'A Inteligência Artificial Generativa chegou.\n',
            ('VEJA', 2023): 'Home office de vez. Fim de semana com inteligência artificial.\n',
        }
        for (site, ano), texto in textos.items():
            (self.limpo / site).mkdir(parents=True, exist_ok=True)
            (self.limpo / site / f'{ano}.txt').write_text(texto, encoding='utf-8')

    def _rodar(self, comando, **opcoes):
        from io import StringIO

        from django.core.management import call_command

        call_command(comando, origem=str(self.limpo), stdout=StringIO(), **opcoes)

    def test_trechos_e_ngramas(self):
        from .corpus import ngramas, trechos

        self.assertEqual(list(trechos('O home office, em 2021, cresceu.')),
                         [['O', 'home', 'office'], ['em'], ['cresceu']])
        formas = ['o', 'fim', 'de', 'semana', 'de', 'trabalho', 'remoto']
        achados = [' '.join(formas[i:j]) for i, j in ngramas(formas)]
        self.assertEqual(achados, ['fim de semana', 'semana de trabalho', 'trabalho remoto'])

    def test_pacotes_e_lista_so_ate_o_corte(self):
        import gzip
        import json

        import numpy as np

        derivados = self.pasta / 'derivados'
        for fonte in ('G1', 'VEJA'):
            self._rodar_em('derivar_corpus', self.limpo, fonte=fonte, destino=str(derivados))

        pacote = derivados / 'G1' / '2021'
        meta = json.loads((pacote / 'meta.json').read_text(encoding='utf-8'))
        self.assertEqual((meta['fonte'], meta['ano'], meta['palavras']), ('G1', 2021, 9))
        with gzip.open(pacote / 'ngramas.tsv.gz', 'rt', encoding='utf-8') as f:
            ngramas = {c[0]: c[1:] for c in (linha.rstrip('\n').split('\t') for linha in f)}
        self.assertEqual(ngramas['home office'], ['2', '2', '0'])
        # Contexto só de forma minúscula fora do dicionário (aqui, vazio: tudo é candidato).
        with gzip.open(pacote / 'contextos.tsv.gz', 'rt', encoding='utf-8') as f:
            contextos = dict(linha.rstrip('\n').split('\t') for linha in f)
        self.assertIn('office', contextos)
        self.assertNotIn('ele', contextos)  # menos de 4 letras
        cooc = np.load(pacote / 'coocorrencias.npz')
        self.assertEqual(len(cooc['vocab']), 0)  # nenhuma forma com 10+ ocorrências

        saida = self.pasta / 'lista.tsv.gz'
        self._rodar_em('gerar_lista_corpus', derivados, ate=2019, saida=str(saida))
        with gzip.open(saida, 'rt', encoding='utf-8') as f:
            linhas = dict(linha.rstrip('\n').split('\t', 1) for linha in f)
        self.assertEqual(linhas['semana'], '2\t2018')
        self.assertEqual(linhas['outro'], '1\t2019')
        self.assertNotIn('office', linhas)
        fontes = (self.pasta / 'lista-fontes.tsv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(fontes, ['fonte\tano\tpalavras', 'G1\t2018\t10', 'G1\t2019\t5'])

    def _rodar_em(self, comando, origem, **opcoes):
        from io import StringIO

        from django.core.management import call_command

        posicionais = [opcoes.pop('fonte')] if 'fonte' in opcoes else []
        call_command(comando, *posicionais, origem=str(origem), stdout=StringIO(), **opcoes)

    def test_carolina_por_ano_de_publicacao(self):
        import gzip
        from io import StringIO

        from django.core.management import call_command

        from .derivados import ler_palavras

        def doc(data, licenca, texto):
            return f"""<TEI><teiHeader><fileDesc><publicationStmt>
              <date type="Download">2021-05-23</date></publicationStmt>
              <sourceDesc><biblFull><fileDesc><publicationStmt>{data}
              <availability><license target="{licenca}">x</license></availability>
              </publicationStmt></fileDesc></biblFull></sourceDesc></fileDesc></teiHeader>
              <text><body><p>{texto}</p></body></text></TEI>"""

        xml = ('<teiCorpus xmlns="http://www.tei-c.org/ns/1.0"><teiHeader/>'
               + doc('<date>2017-10-31</date>', 'cc-by', 'O jabuti ganhou o prêmio.')
               + doc('', 'cc-by-nc', 'Jabuti de novo.')
               + '</teiCorpus>')
        arquivo = self.pasta / 'UNIa.xml.gz'
        with gzip.open(arquivo, 'wt', encoding='utf-8') as f:
            f.write(xml)

        destino = self.pasta / 'derivados'
        call_command('importar_carolina', arquivos=[str(arquivo)], download=str(self.pasta),
                     destino=str(destino), stdout=StringIO())

        pasta = destino / 'CAROLINA_ARQ_BR'
        self.assertEqual(dict(ler_palavras(pasta / '2017'))['jabuti'], 1)
        # Sem data de publicação: vale o ano do download.
        self.assertEqual(dict(ler_palavras(pasta / '2021')), {'jabuti': 1, 'de': 1, 'novo': 1})
        self.assertEqual((pasta / '2021' / 'licencas.tsv').read_text(encoding='utf-8'),
                         'cc-by-nc\t1\n')

        # Segunda execução: retoma pelo parcial, sem reler o .xml.gz.
        arquivo.unlink()
        saida = StringIO()
        call_command('importar_carolina', arquivos=[str(arquivo)], download=str(self.pasta),
                     destino=str(destino), stdout=saida)
        self.assertIn('já processado', saida.getvalue())
        self.assertEqual(dict(ler_palavras(pasta / '2021')), {'jabuti': 1, 'de': 1, 'novo': 1})

    def test_expressoes_novas_e_em_alta(self):
        saida = self.pasta / 'expressoes.tsv'
        self._rodar('expressoes_recentes', ate=2019, minimo=2, min_sites=1, razao=1.4,
                    partes=2, saida=str(saida))

        linhas = saida.read_text(encoding='utf-8').splitlines()
        cabecalho = linhas[0].split('\t')
        dados = {c[0]: dict(zip(cabecalho, c, strict=True))
                 for c in (linha.split('\t') for linha in linhas[1:])}
        self.assertEqual(dados['home office']['situacao'], 'nova')
        self.assertEqual(dados['home office']['ocorr_estudo'], '4')
        self.assertEqual(dados['home office']['sites_estudo'], '2')
        self.assertEqual(dados['home office']['anos'], '2021:2 2022:1 2023:1')
        self.assertEqual(dados['inteligência artificial']['situacao'], 'em alta')
        self.assertEqual(dados['inteligência artificial']['primeiro_ano'], '2018')
        # Uma das três ocorrências no estudo é "Inteligência Artificial".
        self.assertEqual(dados['inteligência artificial']['prop_maiusculas'], '0.33')
        # "fim de semana" tem a mesma frequência antes e depois: não cresceu.
        self.assertNotIn('fim de semana', dados)


class ExtratorApiTests(APITestCase):
    url = '/api/extrator/'

    def setUp(self):
        cache.clear()
        PalavraLexico.objects.bulk_create(PalavraLexico(palavra=p) for p in LEXICO)
        self.leitora = Usuario.objects.create_user('leitora', email='leitora@exemplo.com', password=SENHA)
        token = Token.objects.create(user=self.leitora)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_exige_autenticacao(self):
        self.client.credentials()
        resposta = self.client.post(self.url, {'texto': TEXTO}, format='json')
        self.assertEqual(resposta.status_code, 401)

    def test_devolve_os_candidatos_em_json(self):
        autor = Usuario.objects.create_user('autora', password=SENHA)
        existente = Neologismo.objects.create(
            titulo='Emojificação', definicao='Uso crescente de emojis na escrita.',
            classe_gramatical='Substantivo', autor=autor, status=Neologismo.APROVADO,
        )
        PalavraVolp.objects.create(palavra='adultização')
        PalavraAtestada.objects.create(palavra='tankava', ocorrencias=2, primeiro_ano=2015)

        resposta = self.client.post(self.url, {'texto': TEXTO, 'fonte': 'Jornal X'}, format='json')

        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertEqual(dados['fonte'], 'Jornal X')
        self.assertGreater(dados['total_palavras'], 0)
        self.assertEqual(dados['total_candidatos'], len(dados['candidatos']))
        candidatos = {c['palavra']: c for c in dados['candidatos']}
        self.assertNotIn('maria', candidatos)

        novo = candidatos['chatgptização']
        self.assertEqual(novo['classe_gramatical'], 'Substantivo')
        self.assertEqual(novo['ocorrencias'], 1)
        self.assertIn('A chatgptização da escrita virou tema.', novo['frases'])
        self.assertIsNone(novo['no_neoscopio'])
        self.assertFalse(novo['no_volp'])
        self.assertIsNone(novo['corpus_exclusao'])

        registrado = candidatos['emojificação']['no_neoscopio']
        self.assertEqual(registrado['id'], existente.pk)
        self.assertTrue(registrado['url'].endswith(reverse('web:verbete', args=[existente.pk])))
        self.assertTrue(candidatos['adultização']['no_volp'])
        self.assertEqual(candidatos['tankava']['corpus_exclusao'], {'ocorrencias': 2, 'desde': 2015})
        # Os que já estão no Neoscópio vêm por último.
        self.assertEqual(dados['candidatos'][-1]['palavra'], 'emojificação')

    def test_descarte_pessoal_vale_na_api(self):
        PalavraDescartada.objects.create(usuario=self.leitora, palavra='tankava')

        resposta = self.client.post(self.url, {'texto': TEXTO}, format='json')

        self.assertNotIn('tankava', {c['palavra'] for c in resposta.json()['candidatos']})

    def test_recusa_texto_vazio_ou_longo(self):
        for texto in ('   ', '\x00', 'a' * (MAX_CARACTERES + 1)):
            resposta = self.client.post(self.url, {'texto': texto}, format='json')
            self.assertEqual(resposta.status_code, 400)
            self.assertIn('texto', resposta.json())

    def test_limite_de_analises(self):
        with patch.dict(LIMITES, {'extrator': (1, 3600)}):
            primeira = self.client.post(self.url, {'texto': TEXTO}, format='json')
            segunda = self.client.post(self.url, {'texto': TEXTO}, format='json')

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(segunda.status_code, 429)
        self.assertTrue(0 < int(segunda['Retry-After']) <= 3600)

    def test_site_e_api_dividem_a_cota(self):
        self.client.force_login(self.leitora)
        with patch.dict(LIMITES, {'extrator': (1, 3600)}):
            self.client.post(reverse('web:extrator'), {'texto': TEXTO})
            resposta = self.client.post(self.url, {'texto': TEXTO}, format='json')

        self.assertEqual(resposta.status_code, 429)


class LimparTextoTests(SimpleTestCase):
    def test_tira_nulos_e_espacos_das_pontas(self):
        self.assertEqual(limpar_texto('  meu\x00 texto \n'), 'meu texto')


class MudancaSemanticaTests(SimpleTestCase):
    def test_palavra_que_muda_de_vizinhanca_vem_primeiro(self):
        import random
        import tempfile
        from io import StringIO
        from pathlib import Path

        from django.core.management import call_command

        pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(pasta, ignore_errors=True))
        grupos = {
            'pesca': 'peixe barco anzol pescador lago isca canoa vara margem cardume'.split(),
            'internet': 'internet computador dados site senha servidor link usuário wifi email'.split(),
            'cozinha': 'panela fogão receita tempero forno colher prato sal açúcar massa'.split(),
        }
        sorteio = random.Random(0)

        def texto(rede_com):
            frases = []
            for _ in range(600):
                grupo = sorteio.choice(list(grupos))
                palavras = sorteio.sample(grupos[grupo], 5)
                if grupo == rede_com:
                    palavras.insert(2, 'rede')
                frases.append(' '.join(palavras) + '.')
            return '\n'.join(frases) + '\n'

        for ano, rede_com in ((2018, 'pesca'), (2022, 'internet')):
            (pasta / 'limpo' / 'G1').mkdir(parents=True, exist_ok=True)
            (pasta / 'limpo' / 'G1' / f'{ano}.txt').write_text(texto(rede_com), encoding='utf-8')

        saida = pasta / 'mudanca.tsv'
        call_command('mudanca_semantica', origem=str(pasta / 'limpo'), ate=2019, min_freq=1,
                     dim=8, vizinhos_k=5, janela=2, saida=str(saida), stdout=StringIO())

        linhas = saida.read_text(encoding='utf-8').splitlines()
        self.assertEqual(linhas[1].split('\t')[0], 'rede')


class ColetaTests(SimpleTestCase):
    """Coletor de WordPress com a API simulada."""

    TEXTO = ('<p>A Câmara aprovou o <strong>projeto</strong> de lei que regula as big techs '
             'no país, segundo o relator, que não quis comentar os detalhes da votação.</p>'
             '<figure><figcaption>Legenda da foto</figcaption></figure>'
             '<script>var x = 1;</script><h2>Próximos passos</h2>'
             '<p>O texto segue para o Senado, que deve votar a proposta em uma semana '
             'de esforço concentrado com os líderes dos partidos.</p>')

    def setUp(self):
        import tempfile
        from pathlib import Path

        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.pasta, ignore_errors=True))

    def _post(self, id_, data):
        return {'id': id_, 'date': data, 'link': f'https://exemplo.org/{id_}',
                'title': {'rendered': 'Big techs &#8211; projeto'},
                'content': {'rendered': self.TEXTO}}

    def test_extrai_paragrafos_sem_legenda_nem_script(self):
        from .coleta import ExtratorTexto

        self.assertEqual(ExtratorTexto.extrair(self.TEXTO)[1:], [
            'Próximos passos',
            'O texto segue para o Senado, que deve votar a proposta em uma semana de esforço '
            + 'concentrado com os líderes dos partidos.',
        ])

    def test_coleta_pagina_grava_por_mes_e_nao_repete(self):
        import datetime
        import json

        from .coleta import Arquivo, coletar_wordpress

        paginas = {1: [self._post(1, '2022-01-05T10:00:00'), self._post(2, '2022-02-01T09:00:00')],
                   2: [self._post(2, '2022-02-01T09:00:00'), self._post(3, '2022-02-03T08:00:00')]}
        pedidos = []

        def pedir(url):
            pedidos.append(url)
            pagina = int(url.rsplit('page=', 1)[1])
            return paginas[pagina], {'X-WP-TotalPages': '2'}

        config = {'base': 'https://exemplo.org', 'pausa': 0}
        arquivo = Arquivo('TESTE', self.pasta)
        novas = coletar_wordpress('TESTE', config, arquivo, datetime.date(2022, 1, 1),
                                  pedir=pedir, dormir=lambda s: None, log=lambda m: None)

        self.assertEqual(novas, 3)
        self.assertIn('after=2022-01-01T00%3A00%3A00', pedidos[0])
        self.assertEqual(sorted(p.name for p in (self.pasta / 'TESTE').iterdir()),
                         ['2022-01.jsonl', '2022-02.jsonl'])
        materia = json.loads((self.pasta / 'TESTE' / '2022-01.jsonl').read_text(encoding='utf-8'))
        self.assertEqual(materia['titulo'], 'Big techs – projeto')
        # Recarregado do disco, o arquivo sabe onde parou e não repete.
        de_novo = Arquivo('TESTE', self.pasta)
        self.assertEqual(de_novo.ultima_data, '2022-02-03T08:00:00')
        self.assertFalse(de_novo.gravar({'id': 'TESTE-1', 'data': '2022-01-05T10:00:00'}))

    def test_coleta_para_limpo(self):
        import json
        from io import StringIO

        from django.core.management import call_command

        (self.pasta / 'coleta' / 'TESTE').mkdir(parents=True)
        materias = [
            {'id': 'a', 'data': '2022-03-01T00:00:00', 'titulo': 'Big techs no Congresso',
             'texto': 'O projeto regula as big techs no país.\nOutro parágrafo da matéria.'},
            {'id': 'b', 'data': '2023-01-10T00:00:00', 'titulo': 'Votação adiada',
             'texto': 'O projeto regula as big techs no país. Ficou para fevereiro.'},
        ]
        with open(self.pasta / 'coleta' / 'TESTE' / '2022-03.jsonl', 'w', encoding='utf-8') as f:
            f.write('\n'.join(json.dumps(m, ensure_ascii=False) for m in materias) + '\n')

        call_command('coleta_para_limpo', origem=str(self.pasta / 'coleta'),
                     destino=str(self.pasta / 'limpo'), stdout=StringIO())

        limpo = self.pasta / 'limpo' / 'TESTE'
        self.assertEqual((limpo / '2022.txt').read_text(encoding='utf-8'),
                         'Big techs no Congresso\nO projeto regula as big techs no país.\n'
                         'Outro parágrafo da matéria.\n')
        self.assertEqual((limpo / '2023.txt').read_text(encoding='utf-8'),
                         'Votação adiada\nFicou para fevereiro.\n')
