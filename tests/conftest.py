import io
import re

import pytest
from PIL import Image

from dan import create_app
from dan.extensions import db
from dan.models import Admin
from dan.security import limitador

SENHA = 'senha-de-teste-123'


@pytest.fixture
def app(tmp_path):
    app = create_app('teste', UPLOAD_DIR=str(tmp_path / 'uploads'))
    with app.app_context():
        db.create_all()
        a = Admin(username='admin')
        a.set_password(SENHA)
        db.session.add(a)
        db.session.commit()
        limitador._eventos.clear()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def token(html):
    return re.search(r'name="_csrf" value="([^"]+)"', html).group(1)


@pytest.fixture
def admin(client):
    """Cliente já logado. Retorna (client, csrf)."""
    t = token(client.get('/admin/login').get_data(as_text=True))
    r = client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA})
    assert r.status_code == 302
    return client, token(client.get('/admin/').get_data(as_text=True))


def jpg(w=800, h=600, exif_rot=False):
    b = io.BytesIO()
    kw = {}
    if exif_rot:
        ex = Image.Exif()
        ex[0x0112] = 6
        kw['exif'] = ex
    Image.new('RGB', (w, h), (90, 60, 40)).save(b, 'JPEG', **kw)
    b.seek(0)
    return b


PEDIDO = {
    'nome': 'Maria Teste', 'whatsapp': '+55 21 98888-7777', 'regiao': 'Mão',
    'estilo': 'Blackwork', 'tamanho': 'Pequeno (até 5 cm)',
    'descricao': 'uma teia pequena na mão',
}
FETCH = {'X-Requested-With': 'fetch'}
