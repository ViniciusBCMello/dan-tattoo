import io
import os
from urllib.parse import unquote

from PIL import Image

from dan.extensions import db
from dan.models import Orcamento, Tattoo
from tests.conftest import FETCH, PEDIDO, jpg


def test_paginas_publicas(client):
    for p in ['/', '/galeria', '/inspiracoes', '/orcamento', '/robots.txt']:
        assert client.get(p).status_code == 200, p


def test_inicio_com_textos_padrao(client):
    h = client.get('/').get_data(as_text=True)
    assert 'Rio de Janeiro' in h and 'Bookings Open' in h and 'fine line</em>' in h
    assert 'sobre o estúdio' not in h


def test_calibracao_de_zonas_oculta_fora_do_debug(client):
    assert 'debug-toggle' not in client.get('/inspiracoes').get_data(as_text=True)


def test_prefill_vindo_de_inspiracoes(client):
    h = client.get('/orcamento?regiao=Antebra%C3%A7o&estilo=fine%20line').get_data(as_text=True)
    assert 'value="Antebraço" selected' in h and 'value="Fine line" selected' in h


def test_orcamento_invalido(client):
    r = client.post('/orcamento', data={'nome': 'A'}, headers=FETCH)
    assert r.status_code == 400
    assert set(r.json['erros']) == {'nome', 'contato', 'regiao', 'estilo', 'tamanho', 'descricao'}


def test_orcamento_completo_com_imagem(app, client):
    r = client.post('/orcamento', headers=FETCH, content_type='multipart/form-data',
                    data={**PEDIDO, 'referencia': (jpg(4000, 3000, exif_rot=True), 'r.jpg')})
    assert r.status_code == 200 and r.json['ok']
    assert r.json['whatsapp_url'].startswith('https://wa.me/')
    texto = unquote(r.json['whatsapp_url'].split('text=')[1])
    assert '*Região:* Mão' in texto and 'imagem de referência' in texto

    o = db.session.get(Orcamento, r.json['id'])
    assert o.status == 'novo' and o.referencia.startswith('orcamentos/')
    im = Image.open(os.path.join(app.config['UPLOAD_DIR'], o.referencia))
    assert im.size == (1200, 1600)            # girada pelo EXIF e reduzida
    assert 'exif' not in im.info              # metadados removidos


def test_imagens_invalidas(client):
    casos = [((io.BytesIO(b'nao e imagem'), 'x.jpg'), 'não foi possível ler'),
             ((io.BytesIO(b'x'), 'x.gif'), 'JPG, PNG ou WEBP'),
             ((io.BytesIO(b'0' * (11 * 1024 * 1024)), 'g.jpg'), 'muito grande')]
    for arq, msg in casos:
        r = client.post('/orcamento', headers=FETCH, content_type='multipart/form-data',
                        data={**PEDIDO, 'referencia': arq})
        assert r.status_code == 400 and msg in r.json['erros']['referencia']


def test_gif_disfarcado_de_jpg_recusado(client):
    b = io.BytesIO()
    Image.new('RGB', (10, 10)).save(b, 'GIF')
    b.seek(0)
    r = client.post('/orcamento', headers=FETCH, content_type='multipart/form-data',
                    data={**PEDIDO, 'referencia': (b, 'falso.jpg')})
    assert r.status_code == 400


def test_envio_sem_javascript(client):
    r = client.post('/orcamento', data=PEDIDO)
    assert r.status_code == 200 and 'pedido recebido' in r.get_data(as_text=True)


def test_honeypot(client):
    r = client.post('/orcamento', data={**PEDIDO, 'site': 'spam'}, headers=FETCH)
    assert r.json == {'ok': True, 'whatsapp_url': None}
    assert Orcamento.query.count() == 0


def test_limite_de_pedidos(app, client):
    app.config['LIMITE_ORCAMENTO'] = (2, 600)
    for _ in range(2):
        assert client.post('/orcamento', data=PEDIDO, headers=FETCH).status_code == 200
    r = client.post('/orcamento', data=PEDIDO, headers=FETCH)
    assert r.status_code == 429 and 'muitos pedidos' in r.json['erros']['form']


def test_agenda_desligada(client):
    assert client.get('/agenda').status_code == 404


def test_galeria_publica_usa_media(client):
    db.session.add(Tattoo(categoria='fineline', imagem='gallery/foto01.jpg', destaque=True))
    db.session.commit()
    assert '/media/gallery/foto01.jpg' in client.get('/galeria').get_data(as_text=True)
