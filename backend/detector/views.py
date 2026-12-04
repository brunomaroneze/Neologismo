"""Extrator de neologismos na API, para usar sem passar pelo site."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .analise import MAX_CARACTERES, analisar
from .serializers import ExtratorEntradaSerializer, ExtratorResultadoSerializer


class ExtratorView(APIView):
    """Analisa um texto e devolve os candidatos a neologismo.

    Usa a mesma análise do site: as palavras que a equipe marcou como "não é
    neologismo" ficam de fora para todos; as que o usuário descartou no site,
    só para ele. Cada análise ocupa um worker por alguns segundos, por isso o
    limite de uso próprio (escopo `extrator`).
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'extrator'

    @extend_schema(
        tags=['extrator'],
        summary='Extrair candidatos a neologismo de um texto (experimental)',
        description=(
            'Em fase de testes: o formato da resposta ainda pode mudar. '
            f'Aceita textos de até {MAX_CARACTERES} caracteres. Os candidatos vêm '
            'ordenados: primeiro os que não aparecem em lugar nenhum, depois os '
            'atestados no corpus de exclusão, os do VOLP e, por último, os que já '
            'estão no Neoscópio.'
        ),
        request=ExtratorEntradaSerializer,
        responses={
            200: ExtratorResultadoSerializer,
            400: OpenApiResponse(description='Texto vazio ou longo demais.'),
            401: OpenApiResponse(description='Falta o token de autenticação.'),
            429: OpenApiResponse(description='Limite de análises atingido; veja Retry-After.'),
        },
    )
    def post(self, request):
        entrada = ExtratorEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = analisar(
            entrada.validated_data['texto'], usuario=request.user, com_trechos=False,
        )
        return Response(ExtratorResultadoSerializer({
            'fonte': entrada.validated_data['fonte'],
            'total_palavras': resultado.total_palavras,
            'total_candidatos': len(resultado.candidatos),
            'candidatos': resultado.candidatos,
        }).data)
