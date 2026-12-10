"""Rotas expostas, cabeçalhos e configuração de produção."""
import pytest

from dan import config, create_app
from tests.conftest import FETCH, PEDIDO, SENHA, jpg, token

ROTAS_ADMIN_GET = ['/admin/', '/admin/orcamentos', '/admin/orcamentos/1', '/admin/galeria',
                   '/admin/conteudo', '/admin/estudio', '/admin/faq',
                   '/admin/referencia/orcamentos/' + 'a' * 32 + '.jpg', '/admin/manutencao/previa']
ROTAS_ADMIN_POST = ['/admin/sair', '/admin/orcamentos/1', '/admin/orcamentos/1/excluir',
                    '/admin/galeria/enviar', '/admin/galeria/1', '/admin/conteudo',
                    '/admin/estudio', '/admin/senha', '/admin/orcamentos/1/responder',
                    '/admin/email', '/admin/email/teste', '/admin/faq/secao', '/admin/faq/secao/1',
                    '/admin/faq/pergunta', '/admin/faq/pergunta/1', '/admin/faq/exemplos',
                    '/admin/manutencao']


def test_todas_as_rotas_admin_exigem_login(app, client):
    for rota in ROTAS_ADMIN_GET:
        r = client.get(rota)
        assert r.status_code == 302 and '/admin/login' in r.location, rota
    t = token(client.get('/admin/login').get_data(as_text=True))
    for rota in ROTAS_ADMIN_POST:
        r = client.post(rota, data={'_csrf': t})
        assert r.status_code == 302 and '/admin/login' in r.location, rota


def test_nenhuma_rota_nova_sem_protecao(app):
    """Se alguém criar uma rota nova no admin, este teste lembra de incluí-la acima."""
    rotas = {r.rule for r in app.url_map.iter_rules() if r.endpoint.startswith('admin.')}
    conhecidas = {'/admin/', '/admin/login', '/admin/sair', '/admin/orcamentos',
                  '/admin/orcamentos/<int:id>', '/admin/orcamentos/<int:id>/excluir',
                  '/admin/referencia/<path:caminho>', '/admin/galeria', '/admin/galeria/enviar',
                  '/admin/galeria/<int:id>', '/admin/conteudo', '/admin/estudio', '/admin/senha',
                  '/admin/orcamentos/<int:id>/responder', '/admin/email', '/admin/email/teste',
                  '/admin/faq', '/admin/faq/secao', '/admin/faq/secao/<int:id>',
                  '/admin/faq/pergunta', '/admin/faq/pergunta/<int:id>', '/admin/faq/exemplos',
                  '/admin/manutencao', '/admin/manutencao/previa'}
    assert rotas == conhecidas


def test_post_sem_csrf_recusado(admin):
    client, _ = admin
    r = client.post('/admin/estudio', data={'instagram': '@hacker'})
    assert r.status_code == 400


def test_referencias_de_clientes_nao_sao_publicas(app, client):
    r = client.post('/orcamento', headers=FETCH, content_type='multipart/form-data',
                    data={**PEDIDO, 'referencia': (jpg(), 'r.jpg')})
    from dan.models import Orcamento
    from dan.extensions import db
    ref = db.session.get(Orcamento, r.json['id']).referencia
    assert client.get(f'/media/{ref}').status_code == 404
    assert client.get(f'/static/../instance/uploads/{ref}').status_code == 404


@pytest.mark.parametrize('caminho', [
    '/media/../dan.db', '/media/gallery/../orcamentos/x.jpg', '/media/gallery/sub/x.jpg',
    '/media/orcamentos/x.jpg', '/media/%2e%2e/%2e%2e/.env', '/static/../.env',
    '/static/../instance/dan.db', '/.env', '/instance/dan.db', '/app.py',
])
def test_arquivos_sensiveis_inacessiveis(client, caminho):
    assert client.get(caminho).status_code == 404


def test_referencia_admin_sem_path_traversal(admin):
    client, _ = admin
    for p in ['../../dan.db', 'orcamentos/../../.env', 'gallery/foto01.jpg', 'orcamentos/nao-uuid.jpg']:
        assert client.get('/admin/referencia/' + p).status_code == 404, p


def test_cabecalhos_de_seguranca(client):
    h = client.get('/').headers
    csp = h['Content-Security-Policy']
    assert "script-src 'self' 'nonce-" in csp and "'unsafe-inline'" not in csp.split('script-src')[1].split(';')[0]
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    assert h['X-Content-Type-Options'] == 'nosniff'
    assert h['X-Frame-Options'] == 'DENY'
    assert 'Strict-Transport-Security' not in h          # só em produção


def test_sem_javascript_inline(client, admin):
    """Com CSP estrita, scripts e handlers inline seriam bloqueados — e são vetor de XSS."""
    import re
    c, _ = admin
    paginas = ['/', '/galeria', '/inspiracoes', '/orcamento', '/admin/', '/admin/galeria',
               '/admin/orcamentos', '/admin/conteudo', '/admin/estudio']
    for p in paginas:
        h = c.get(p).get_data(as_text=True)
        assert not re.search(r'\son(click|error|submit|load|change)=', h), p
        assert not re.search(r'<script(?![^>]*\bsrc=)', h), p


def test_admin_sem_cache_e_noindex(admin):
    client, _ = admin
    h = client.get('/admin/').headers
    assert h['Cache-Control'] == 'no-store' and 'noindex' in h['X-Robots-Tag']


def test_erro_404_e_500_sem_detalhes(tmp_path):
    from dan.extensions import db
    app = create_app('teste', UPLOAD_DIR=str(tmp_path))

    @app.route('/_quebra')
    def _quebra():
        raise RuntimeError('segredo interno')

    with app.app_context():
        db.create_all()
        client = app.test_client()
        r = client.get('/nao-existe')
        assert r.status_code == 404 and 'página não encontrada' in r.get_data(as_text=True)
        r = client.get('/_quebra')
    assert r.status_code == 500
    assert 'segredo interno' not in r.get_data(as_text=True)
    assert 'Traceback' not in r.get_data(as_text=True)


def test_login_redireciona_so_para_o_proprio_site(client):
    t = token(client.get('/admin/login').get_data(as_text=True))
    for alvo in ['https://malicioso.com', '//malicioso.com', '/\\malicioso.com']:
        r = client.post(f'/admin/login?next={alvo}', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA})
        assert r.location.endswith('/admin/'), alvo
        client.post('/admin/sair', data={'_csrf': token(client.get('/admin/').get_data(as_text=True))})
        t = token(client.get('/admin/login').get_data(as_text=True))


def test_bloqueio_apos_falhas_de_login(client):
    t = token(client.get('/admin/login').get_data(as_text=True))
    for _ in range(5):
        assert client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': 'x'}).status_code == 401
    r = client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA})
    assert r.status_code == 429


def test_producao_recusa_configuracao_insegura(monkeypatch):
    monkeypatch.delenv('SECRET_KEY', raising=False)
    monkeypatch.setattr(config.Producao, 'SECRET_KEY', config.CHAVE_DEV)
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        create_app('producao')


def test_producao_com_configuracao_valida(monkeypatch, tmp_path):
    chave = 'k' * 48
    monkeypatch.setenv('SECRET_KEY', chave)
    monkeypatch.setenv('DATABASE_URL', 'sqlite://')
    monkeypatch.setattr(config.Producao, 'SECRET_KEY', chave)
    app = create_app('producao', UPLOAD_DIR=str(tmp_path), SQLALCHEMY_DATABASE_URI='sqlite://')
    assert not app.debug
    assert app.config['SESSION_COOKIE_SECURE'] and app.config['REMEMBER_COOKIE_SECURE']
    with app.app_context():
        from dan.extensions import db
        db.create_all()
        h = app.test_client().get('/').headers
    assert 'max-age=31536000' in h['Strict-Transport-Security']


def test_url_postgres_normalizada(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'postgres://u:s@h:5432/db')
    assert config._url_banco() == 'postgresql+psycopg://u:s@h:5432/db'
