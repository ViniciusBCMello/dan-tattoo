"""Upload e tratamento de imagens com Pillow."""
import os
import re
import uuid

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

from ..i18n import _

QUALIDADE_JPEG = 85
NOME_GERADO = re.compile(r'^[0-9a-f]{32}\.jpg$')   # nomes criados por salvar_imagem


class ImagemInvalida(ValueError):
    pass


def pasta(subpasta):
    """Pasta de uploads (dentro de UPLOAD_DIR), criada se não existir."""
    caminho = os.path.join(current_app.config['UPLOAD_DIR'], subpasta)
    os.makedirs(caminho, exist_ok=True)
    return caminho


def salvar_imagem(arquivo, subpasta, max_lado):
    """Valida e salva a imagem. Retorna o caminho relativo ("subpasta/nome.jpg") ou None sem envio.

    - confere extensão, tamanho e se é mesmo uma imagem
    - recusa imagens gigantes em pixels (bomba de descompressão)
    - corrige a rotação do celular (EXIF) e remove metadados (ex.: localização GPS)
    - reduz para no máximo `max_lado` px e salva como JPEG com nome aleatório
    """
    if arquivo is None or not arquivo.filename:
        return None

    cfg = current_app.config
    ext = arquivo.filename.rsplit('.', 1)[-1].lower() if '.' in arquivo.filename else ''
    if ext not in cfg['EXTENSOES_IMAGEM']:
        raise ImagemInvalida(_('envie uma imagem JPG, PNG ou WEBP'))

    arquivo.stream.seek(0, os.SEEK_END)
    tamanho = arquivo.stream.tell()
    arquivo.stream.seek(0)
    if tamanho > cfg['MAX_BYTES_ARQUIVO']:
        raise ImagemInvalida(_('a imagem é muito grande (máx. 10 MB)'))

    Image.MAX_IMAGE_PIXELS = cfg['MAX_PIXELS_IMAGEM']
    try:
        img = Image.open(arquivo.stream)
        if img.format not in ('JPEG', 'PNG', 'WEBP', 'MPO'):
            raise ImagemInvalida(_('envie uma imagem JPG, PNG ou WEBP'))
        img.verify()                      # detecta arquivo corrompido / falso
        arquivo.stream.seek(0)
        img = Image.open(arquivo.stream)
        img = ImageOps.exif_transpose(img)
    except Image.DecompressionBombError:
        raise ImagemInvalida(_('a imagem tem resolução grande demais'))
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        if isinstance(e, ImagemInvalida):
            raise
        raise ImagemInvalida(_('não foi possível ler a imagem enviada'))

    if img.mode in ('RGBA', 'LA', 'P'):
        img = img.convert('RGBA')
        fundo = Image.new('RGB', img.size, (255, 255, 255))
        fundo.paste(img, mask=img.split()[-1])
        img = fundo
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    img.thumbnail((max_lado, max_lado), Image.Resampling.LANCZOS)

    nome = f'{uuid.uuid4().hex}.jpg'
    img.save(os.path.join(pasta(subpasta), nome), 'JPEG', quality=QUALIDADE_JPEG, optimize=True)
    return f'{subpasta}/{nome}'


def apagar(caminho_relativo):
    """Apaga um upload gerado pelo sistema. Nunca apaga arquivos com outros nomes (ex.: foto01.jpg)."""
    if not caminho_relativo:
        return
    subpasta, _, nome = caminho_relativo.replace('\\', '/').rpartition('/')
    if not NOME_GERADO.match(nome) or subpasta not in ('gallery', 'site', 'orcamentos'):
        return
    try:
        os.remove(os.path.join(current_app.config['UPLOAD_DIR'], subpasta, nome))
    except FileNotFoundError:
        pass
    except OSError as e:                  # ex.: arquivo aberto no Windows — não derruba a ação
        current_app.logger.warning('não foi possível apagar %s: %s', caminho_relativo, e)
