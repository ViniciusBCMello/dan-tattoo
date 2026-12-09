import io
import os
import re

from PIL import Image

from dan.extensions import db
from dan.models import Orcamento, Tattoo
from tests.conftest import FETCH, PEDIDO, SENHA, jpg, token


def _pedido(client, com_imagem=True):
    data = dict(PEDIDO)
    if com_imagem:
        data['referencia'] = (jpg(), 'r.jpg')
    r = client.post('/orcamento', headers=FETCH, content_type='multipart/form-data', data=data)
    return r.json['id']


def test_login_e_logout(client):
    t = token(client.get('/admin/login').get_data(as_text=True))
    assert client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': 'errada'}).status_code == 401
    assert client.post('/admin/login', data={'_csrf': t, 'usuario': 'ninguem', 'senha': 'x'}).status_code == 401
    assert client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA}).status_code == 302
    t = token(client.get('/admin/').get_data(as_text=True))
    client.post('/admin/sair', data={'_csrf': t})
    assert client.get('/admin/').status_code == 302


def test_painel(admin):
    client, _ = admin
    _pedido(client, com_imagem=False)
    h = client.get('/admin/').get_data(as_text=True)
    assert 'Maria Teste' in h and 'pedidos novos' in h
    assert re.search(r'class="qtd">1<', h)


def test_gestao_de_orcamento(app, admin):
    client, t = admin
    pid = _pedido(client)
    assert 'Maria Teste' in client.get('/admin/orcamentos?status=novo').get_data(as_text=True)
    assert 'Maria Teste' not in client.get('/admin/orcamentos?status=aprovado').get_data(as_text=True)

    h = client.get(f'/admin/orcamentos/{pid}').get_data(as_text=True)
    assert 'wa.me/5521988887777' in h
    ref = db.session.get(Orcamento, pid).referencia
    r = client.get(f'/admin/referencia/{ref}')
    assert r.status_code == 200 and r.mimetype == 'image/jpeg'
    r.close()

    client.post(f'/admin/orcamentos/{pid}', data={'_csrf': t, 'status': 'aprovado', 'nota_interna': 'R$ 400'})
    o = db.session.get(Orcamento, pid)
    db.session.refresh(o)
    assert (o.status, o.nota_interna) == ('aprovado', 'R$ 400')

    client.post(f'/admin/orcamentos/{pid}/excluir', data={'_csrf': t})
    assert db.session.get(Orcamento, pid) is None
    assert not os.path.exists(os.path.join(app.config['UPLOAD_DIR'], ref))


def test_galeria_upload_editar_reordenar_excluir(app, admin):
    client, t = admin
    client.post('/admin/galeria/enviar', content_type='multipart/form-data', data={
        '_csrf': t, 'categoria': 'blackwork', 'titulo': 'Teia', 'destaque': '1',
        'fotos': [(jpg(3000, 2000), 'a.jpg'), (jpg(), 'b.png'), (io.BytesIO(b'xx'), 'falsa.jpg')]})
    h = client.get('/admin/galeria').get_data(as_text=True)
    assert '2 foto(s) publicada(s)' in h and 'falsa.jpg' in h

    fotos = Tattoo.query.order_by(Tattoo.ordem).all()
    assert len(fotos) == 2 and all(f.destaque and f.titulo == 'Teia' for f in fotos)
    arq = os.path.join(app.config['UPLOAD_DIR'], fotos[0].imagem)
    assert max(Image.open(arq).size) == 2000
    assert client.get('/media/' + fotos[0].imagem).status_code == 200
    n1, n2 = fotos[0].id, fotos[1].id

    r = client.post(f'/admin/galeria/{n1}', data={'_csrf': t, 'acao': 'destaque'}, headers=FETCH)
    assert r.json == {'ok': True, 'destaque': False, 'visivel': True}

    client.post(f'/admin/galeria/{n1}', data={'_csrf': t, 'acao': 'descer'})
    assert [f.id for f in Tattoo.query.order_by(Tattoo.ordem)] == [n2, n1]

    client.post(f'/admin/galeria/{n1}', data={'_csrf': t, 'acao': 'salvar', 'titulo': 'Nova', 'categoria': 'ornamental'})
    x = db.session.get(Tattoo, n1)
    db.session.refresh(x)
    assert (x.titulo, x.categoria) == ('Nova', 'ornamental')

    client.post(f'/admin/galeria/{n1}', data={'_csrf': t, 'acao': 'excluir'})
    assert not os.path.exists(arq)


def test_excluir_foto_original_nao_apaga_arquivo(app, admin):
    client, t = admin
    pasta = os.path.join(app.config['UPLOAD_DIR'], 'gallery')
    os.makedirs(pasta, exist_ok=True)
    original = os.path.join(pasta, 'foto01.jpg')
    Image.new('RGB', (10, 10)).save(original)
    db.session.add(Tattoo(categoria='fineline', imagem='gallery/foto01.jpg'))
    db.session.commit()
    tid = Tattoo.query.first().id
    client.post(f'/admin/galeria/{tid}', data={'_csrf': t, 'acao': 'excluir'})
    assert os.path.exists(original)


def test_textos_do_site(admin):
    client, t = admin
    client.post('/admin/conteudo', content_type='multipart/form-data', data={
        '_csrf': t, 'hero_titulo': 'Dan', 'hero_subtitulo': 'tattoo artist', 'hero_local': 'Lisboa',
        'hero_status': 'Agenda aberta', 'frase': 'linha um\n*destaque <b>*', 'sobre_titulo': 'sobre',
        'sobre_texto': 'Bio do artista.', 'rodape_local': 'Lisboa', 'sobre_imagem': (jpg(), 'eu.jpg')})
    h = client.get('/').get_data(as_text=True)
    assert 'Agenda aberta' in h and 'Bio do artista.' in h and '/media/site/' in h
    assert '<em style="color: var(--earth);">destaque &lt;b&gt;</em>' in h


def test_dados_do_estudio_e_whatsapp(admin):
    client, t = admin
    client.post('/admin/estudio', data={'_csrf': t, 'estudio_nome': 'dan.', 'whatsapp': '+351 911 111 111',
                                        'instagram': '@dan.tattoo', 'endereco': 'Rua X, 10',
                                        'horarios': 'seg a sex', 'categorias': 'fineline\nAquarela'})
    h = client.get('/').get_data(as_text=True)
    assert 'Rua X, 10' in h and 'instagram.com/dan.tattoo' in h
    assert 'Aquarela' in client.get('/admin/galeria').get_data(as_text=True)
    r = client.post('/orcamento', headers=FETCH, data=PEDIDO)
    assert 'wa.me/351911111111' in r.json['whatsapp_url']
    h = client.post('/admin/estudio', data={'_csrf': t, 'whatsapp': '123'}, follow_redirects=True)
    assert 'WhatsApp inválido' in h.get_data(as_text=True)


def test_trocar_senha(admin):
    client, t = admin
    h = client.post('/admin/senha', data={'_csrf': t, 'atual': SENHA, 'nova': 'outra-senha-456',
                                          'confirmar': 'outra-senha-456'}, follow_redirects=True)
    assert 'senha alterada' in h.get_data(as_text=True)
    h = client.post('/admin/senha', data={'_csrf': t, 'atual': 'errada', 'nova': 'x' * 10,
                                          'confirmar': 'x' * 10}, follow_redirects=True)
    assert 'senha atual incorreta' in h.get_data(as_text=True)


def test_cli_criar_admin(app):
    r = app.test_cli_runner().invoke(args=['criar-admin', '--usuario', 'dono', '--senha', 'senha-forte-123'])
    assert 'criado' in r.output
    r = app.test_cli_runner().invoke(args=['criar-admin', '--usuario', 'dono', '--senha', 'curta'])
    assert r.exit_code != 0


def test_aviso_de_senha_curta(app, client):
    from dan.extensions import db
    from dan.models import Admin
    a = Admin(username='curta')
    a.set_password('abc12345')
    db.session.add(a)
    db.session.commit()
    t = token(client.get('/admin/login').get_data(as_text=True))
    client.post('/admin/login', data={'_csrf': t, 'usuario': 'curta', 'senha': 'abc12345'})
    h = client.get('/admin/').get_data(as_text=True)
    assert 'curta demais' in h
    t = token(h)
    client.post('/admin/senha', data={'_csrf': t, 'atual': 'abc12345', 'nova': 'nova-senha-longa', 'confirmar': 'nova-senha-longa'})
    assert 'curta demais' not in client.get('/admin/').get_data(as_text=True)


def test_senha_forte_sem_aviso(admin):
    client, _ = admin
    assert 'curta demais' not in client.get('/admin/').get_data(as_text=True)
