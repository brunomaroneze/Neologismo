from django import forms

from .html import limpar, tem_imagem, texto
from .models import Comentario, Post


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ['titulo', 'conteudo']
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'entrada', 'maxlength': 200}),
            # Sem JavaScript, o campo aparece como texto com HTML; com ele,
            # vira o editor visual (blog/static/blog/editor.js).
            'conteudo': forms.Textarea(
                attrs={'class': 'entrada', 'rows': 18, 'data-editor-campo': ''},
            ),
        }

    def clean_titulo(self):
        titulo = ' '.join(self.cleaned_data['titulo'].split())
        if len(titulo) < 3:
            raise forms.ValidationError('Dê um título com pelo menos 3 caracteres.')
        return titulo

    def clean_conteudo(self):
        conteudo = limpar(self.cleaned_data['conteudo'])
        if len(texto(conteudo)) < 20 and not tem_imagem(conteudo):
            raise forms.ValidationError('Escreva o texto do post (pelo menos 20 caracteres).')
        return conteudo


class ComentarioForm(forms.ModelForm):
    class Meta:
        model = Comentario
        fields = ['texto']
        labels = {'texto': 'Escreva um comentário'}
        widgets = {
            'texto': forms.Textarea(attrs={'class': 'entrada', 'rows': 3, 'maxlength': 2000}),
        }

    def clean_texto(self):
        valor = self.cleaned_data['texto'].strip()
        if len(valor) < 2:
            raise forms.ValidationError('O comentário está vazio.')
        return valor
