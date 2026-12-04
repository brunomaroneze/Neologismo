"""Entrada e saída do extrator na API (POST /api/extrator/).

Os campos da resposta são os mesmos do CSV do site (exportacao.py), em JSON.
"""

from django.conf import settings
from django.urls import reverse
from rest_framework import serializers

from .analise import MAX_CARACTERES


class ExtratorEntradaSerializer(serializers.Serializer):
    # O site corta o texto longo e avisa na tela; na API, quem chama é um
    # programa, que não veria o aviso. Por isso o texto longo é recusado.
    texto = serializers.CharField(
        max_length=MAX_CARACTERES,
        help_text=f'Texto a analisar, com até {MAX_CARACTERES} caracteres.',
    )
    fonte = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default='',
        help_text='De onde vem o texto (opcional). Volta igual na resposta.',
    )

    def validate_texto(self, valor):
        valor = valor.replace('\x00', '').strip()
        if not valor:
            raise serializers.ValidationError('O texto está vazio.')
        return valor


class VerbeteSerializer(serializers.Serializer):
    id = serializers.IntegerField(source='pk')
    titulo = serializers.CharField()
    url = serializers.SerializerMethodField()

    def get_url(self, neologismo) -> str:
        return settings.SITE_URL + reverse('web:verbete', args=[neologismo.pk])


class CorpusExclusaoSerializer(serializers.Serializer):
    ocorrencias = serializers.IntegerField()
    desde = serializers.IntegerField(source='primeiro_ano', allow_null=True)


class CandidatoSerializer(serializers.Serializer):
    palavra = serializers.CharField()
    lema = serializers.CharField()
    classe_gramatical = serializers.CharField(source='classe')
    ocorrencias = serializers.IntegerField()
    frases = serializers.ListField(child=serializers.CharField())
    no_neoscopio = VerbeteSerializer(
        source='registrado', allow_null=True,
        help_text='O verbete, se a palavra já está no Neoscópio; senão, null.',
    )
    no_volp = serializers.BooleanField()
    corpus_exclusao = CorpusExclusaoSerializer(
        source='atestacao', allow_null=True,
        help_text='Atestações raras no corpus de exclusão (2007–2019); senão, null.',
    )


class ExtratorResultadoSerializer(serializers.Serializer):
    fonte = serializers.CharField()
    total_palavras = serializers.IntegerField()
    total_candidatos = serializers.IntegerField()
    candidatos = CandidatoSerializer(many=True)
