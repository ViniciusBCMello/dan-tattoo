"""Onde as imagens enviadas ficam guardadas.

- "local": pasta UPLOAD_DIR no disco (desenvolvimento ou servidor próprio)
- "supabase": Supabase Storage (Vercel e outras hospedagens sem disco permanente)

Os caminhos são sempre relativos, ex.: "gallery/abc.jpg". As pastas "gallery" e "site"
são públicas; "orcamentos" (referências dos clientes) é privada e só sai pelo admin.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import quote

from flask import current_app

PASTAS = ('gallery', 'site', 'orcamentos')
PRIVADAS = ('orcamentos',)


class ErroArmazenamento(RuntimeError):
    pass


def backend():
    return current_app.config['ARMAZENAMENTO']


def _validar(caminho):
    pasta, _, nome = (caminho or '').partition('/')
    if pasta not in PASTAS or not nome or '/' in nome or '..' in nome or '\\' in nome:
        raise ErroArmazenamento(f'caminho inválido: {caminho!r}')
    return pasta


# ── Supabase Storage (API REST) ──────────────────────────────
def _bucket(pasta):
    cfg = current_app.config
    return cfg['SUPABASE_BUCKET_PRIVADO'] if pasta in PRIVADAS else cfg['SUPABASE_BUCKET_PUBLICO']


def _cabecalhos(extra=None):
    chave = current_app.config['SUPABASE_SERVICE_KEY']
    h = {'apikey': chave}
    if chave.startswith('eyJ'):                 # chave antiga (JWT "service_role")
        h['Authorization'] = f'Bearer {chave}'
    h.update(extra or {})
    return h


def _requisicao(metodo, caminho_api, dados=None, cabecalhos=None):
    """Chamada à API do Supabase Storage. Retorna (status, corpo em bytes)."""
    url = f"{current_app.config['SUPABASE_URL']}/storage/v1/{caminho_api}"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=_cabecalhos(cabecalhos))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        raise ErroArmazenamento(f'Supabase Storage indisponível: {e}') from e


def _objeto(caminho):
    pasta = _validar(caminho)
    return f'{_bucket(pasta)}/{quote(caminho)}'


# ── operações ────────────────────────────────────────────────
def salvar(caminho, dados, tipo='image/jpeg'):
    if backend() == 'supabase':
        status, corpo = _requisicao('POST', f'object/{_objeto(caminho)}', dados, {
            'Content-Type': tipo, 'x-upsert': 'true',
            'cache-control': 'max-age=31536000',     # nomes são únicos: o arquivo nunca muda
        })
        if status >= 300:
            raise ErroArmazenamento(f'falha ao enviar {caminho} ({status}): {corpo[:200]!r}')
        return
    _validar(caminho)
    destino = os.path.join(current_app.config['UPLOAD_DIR'], *caminho.split('/'))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, 'wb') as f:
        f.write(dados)


def ler(caminho):
    """Conteúdo do arquivo, ou None se não existir."""
    if backend() == 'supabase':
        status, corpo = _requisicao('GET', f'object/authenticated/{_objeto(caminho)}')
        if status == 200:
            return corpo
        if status in (400, 404):
            return None
        raise ErroArmazenamento(f'falha ao ler {caminho} ({status})')
    _validar(caminho)
    try:
        with open(os.path.join(current_app.config['UPLOAD_DIR'], *caminho.split('/')), 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def apagar(caminho):
    """Remove o arquivo. Falhas só vão para o log (nunca impedem a ação do admin)."""
    try:
        if backend() == 'supabase':
            status, corpo = _requisicao('DELETE', f'object/{_objeto(caminho)}')
            if status >= 300 and status not in (400, 404):
                current_app.logger.warning('não foi possível apagar %s (%s)', caminho, status)
            return
        _validar(caminho)
        os.remove(os.path.join(current_app.config['UPLOAD_DIR'], *caminho.split('/')))
    except FileNotFoundError:
        pass
    except (OSError, ErroArmazenamento) as e:   # ex.: arquivo aberto no Windows
        current_app.logger.warning('não foi possível apagar %s: %s', caminho, e)


def url_publica(caminho):
    """URL direta (CDN do Supabase) de uma imagem pública."""
    pasta = _validar(caminho)
    if pasta in PRIVADAS:
        raise ErroArmazenamento('arquivo privado não tem URL pública')
    return (f"{current_app.config['SUPABASE_URL']}/storage/v1/object/public/"
            f"{current_app.config['SUPABASE_BUCKET_PUBLICO']}/{quote(caminho)}")


# ── preparação (comando flask preparar-supabase) ─────────────
def criar_buckets():
    """Cria os dois buckets se não existirem. Retorna lista de mensagens."""
    cfg = current_app.config
    saida = []
    for nome, publico in ((cfg['SUPABASE_BUCKET_PUBLICO'], True), (cfg['SUPABASE_BUCKET_PRIVADO'], False)):
        corpo = json.dumps({'id': nome, 'name': nome, 'public': publico,
                            'file_size_limit': cfg['MAX_BYTES_ARQUIVO'],
                            'allowed_mime_types': ['image/jpeg']}).encode()
        status, resp = _requisicao('POST', 'bucket', corpo, {'Content-Type': 'application/json'})
        if status < 300:
            saida.append(f'bucket "{nome}" criado ({"público" if publico else "privado"})')
        elif b'already exists' in resp.lower() or b'duplicate' in resp.lower() or status == 409:
            saida.append(f'bucket "{nome}" já existia')
        else:
            raise ErroArmazenamento(f'não foi possível criar o bucket {nome} ({status}): {resp[:200]!r}')
    return saida
