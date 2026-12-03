"""Imagens enviadas pelo editor do blog."""

from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
LARGURA_MAXIMA = 1600
# Teto de pixels antes de abrir: uma imagem pequena em bytes pode declarar
# dimensões enormes e estourar a memória do worker (bomba de descompressão).
MAX_PIXELS = 40_000_000


class ImagemInvalida(Exception):
    pass


def salvar(arquivo):
    """Reprocessa a imagem e devolve a URL pública.

    Toda imagem é reaberta e regravada pelo Pillow: o que vai para o disco é
    sempre um JPEG ou PNG novo, sem metadados (EXIF com GPS de foto de
    celular) e nunca o arquivo original do usuário.
    """
    if arquivo.size > MAX_BYTES:
        raise ImagemInvalida('A imagem passa de 8 MB.')
    try:
        with Image.open(arquivo) as imagem:
            if imagem.width * imagem.height > MAX_PIXELS:
                raise ImagemInvalida('A imagem é grande demais. Reduza antes de enviar.')
            imagem = ImageOps.exif_transpose(imagem)
            if imagem.width > LARGURA_MAXIMA:
                altura = round(imagem.height * LARGURA_MAXIMA / imagem.width)
                imagem = imagem.resize((LARGURA_MAXIMA, altura), Image.Resampling.LANCZOS)
            transparente = imagem.mode in ('RGBA', 'LA') or (
                imagem.mode == 'P' and 'transparency' in imagem.info
            )
            saida = BytesIO()
            if transparente:
                imagem.convert('RGBA').save(saida, 'PNG', optimize=True)
                extensao = 'png'
            else:
                imagem.convert('RGB').save(
                    saida, 'JPEG', quality=85, optimize=True, progressive=True,
                )
                extensao = 'jpg'
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as erro:
        raise ImagemInvalida('Envie uma imagem JPG, PNG, GIF ou WebP.') from erro

    caminho = f'blog/{timezone.now():%Y/%m}/{uuid4().hex}.{extensao}'
    return default_storage.url(default_storage.save(caminho, ContentFile(saida.getvalue())))
