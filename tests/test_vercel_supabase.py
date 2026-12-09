"""Vercel + Supabase: imagens no Storage, cron que mantém o banco ativo, limite no banco e configuração."""
import json
import pathlib
from datetime import timedelta

import pytest

from dan import config, create_app
from dan.extensions import db
from dan.models import Orcamento, SiteConfig, Tattoo, Tentativa, agora_utc
from dan.services import armazenamento, conteudo
from tests.conftest import FETCH, PEDIDO, SENHA, jpg, token

SUPABASE = 'https://abc123.supabase.co'


class FakeStorage:
    """Imita a API REST do Supabase Storage, guardando os objetos num dicionário."""

    def __init__(self):
        self.objetos, self.chamadas, self.falhar = {}, [], False

    def __call__(self, metodo, caminho_api, dados=None, cabecalhos=None):
        from flask import current_app
        self.chamadas.append((metodo, caminho_api, armazenamento._cabecalhos(cabecalhos)))
        assert current_app.config['SUPABASE_URL'] == SUPABASE
        if self.falhar:
            raise armazenamento.ErroArmazenamento('fora do ar')
        if caminho_api == 'bucket':
            return 200, b'{}'
        if metodo == 'POST':
            self.objetos[caminho_api.removeprefix('object/')] = dados
            return 200, b'{}'
        if metodo == 'GET':
            chave = caminho_api.removeprefix('object/authenticated/')
            return (200, self.objetos[chave]) if chave in self.objetos else (400, b'not found')
        if metodo == 'DELETE':
            return (200, b'{}') if self.objetos.pop(caminho_api.removeprefix('object/'), None) else (400, b'')
        raise AssertionError(metodo)


@pytest.fixture
def storage(app, monkeypatch):
    fake = FakeStorage()
    app.config.update(ARMAZENAMENTO='supabase', SUPABASE_URL=SUPABASE, SUPABASE_SERVICE_KEY='sb_secret_teste')
    monkeypatch.setattr(armazenamento, '_requisicao', fake)
    return fake


# ── imagens no Supabase Storage ──────────────────────────────
def test_galeria_vai_para_bucket_publico(admin, storage):
    client, t = admin
    client.post('/admin/galeria/enviar', content_type='multipart/form-data',
                data={'_csrf': t, 'categoria': 'fineline', 'fotos': [(jpg(), 'a.jpg')]})
    foto = Tattoo.query.one()
    assert f'publico/{foto.imagem}' in storage.objetos
    url = f'{SUPABASE}/storage/v1/object/public/publico/{foto.imagem}'
    r = client.get('/galeria')
    assert url in r.get_data(as_text=True)
    assert SUPABASE in r.headers['Content-Security-Policy']            # navegador pode carregar
    assert client.get(f'/media/{foto.imagem}').location == url          # links antigos redirecionam

    client.post(f'/admin/galeria/{foto.id}', data={'_csrf': t, 'acao': 'excluir'})
    assert storage.objetos == {}


def test_referencia_do_cliente_vai_para_bucket_privado(app, admin, storage):
    client, _ = admin
    conteudo.salvar({'notificar_pedidos': '1', 'email_notificacao': 'dan@exemplo.com'})
    db.session.commit()
    r = client.post('/orcamento', headers=FETCH, data={**PEDIDO, 'referencia': (jpg(), 'r.jpg')})
    ref = db.session.get(Orcamento, r.json['id']).referencia
    assert list(storage.objetos) == [f'privado/{ref}']
    # só o admin vê, pelo servidor (não existe URL pública)
    img = client.get(f'/admin/referencia/{ref}')
    assert img.status_code == 200 and img.data == storage.objetos[f'privado/{ref}']
    with pytest.raises(armazenamento.ErroArmazenamento):
        armazenamento.url_publica(ref)
    # o aviso por e-mail leva a imagem lida do Storage
    [msg] = app.extensions['emails_enviados']
    assert len(list(msg.iter_attachments())) == 1


def test_referencia_inexistente_no_storage(admin, storage):
    client, _ = admin
    assert client.get('/admin/referencia/orcamentos/' + 'a' * 32 + '.jpg').status_code == 404


def test_storage_fora_do_ar_da_mensagem_amigavel(client, storage):
    storage.falhar = True
    r = client.post('/orcamento', headers=FETCH, data={**PEDIDO, 'referencia': (jpg(), 'r.jpg')})
    assert r.status_code == 400 and 'não foi possível guardar a imagem' in r.json['erros']['referencia']
    assert Orcamento.query.count() == 0


@pytest.mark.parametrize('chave, com_bearer', [('sb_secret_abc', False), ('eyJhbGciOi.xx.yy', True)])
def test_cabecalhos_da_chave(app, chave, com_bearer):
    app.config['SUPABASE_SERVICE_KEY'] = chave
    h = armazenamento._cabecalhos()
    assert h['apikey'] == chave and ('Authorization' in h) == com_bearer


@pytest.mark.parametrize('ruim', ['../x.jpg', 'gallery/../orcamentos/x.jpg', 'outra/x.jpg', 'gallery/', 'gallery/a/b.jpg'])
def test_caminho_invalido_e_recusado(app, ruim):
    with pytest.raises(armazenamento.ErroArmazenamento):
        armazenamento._validar(ruim)


def test_comandos_de_migracao(app, storage, tmp_path):
    runner = app.test_cli_runner()
    assert 'criado' in runner.invoke(args=['preparar-supabase']).output
    (tmp_path / 'gallery').mkdir()
    (tmp_path / 'gallery' / 'foto01.jpg').write_bytes(jpg().getvalue())
    (tmp_path / 'gallery' / 'leiame.txt').write_text('x')
    r = runner.invoke(args=['enviar-uploads', '--pasta', str(tmp_path)])
    assert '1 imagem(ns) enviada(s)' in r.output and 'publico/gallery/foto01.jpg' in storage.objetos


def test_copiar_dados_para_outro_banco(app, tmp_path):
    from sqlalchemy import create_engine, text
    conteudo.salvar({'hero_status': 'agenda aberta'})
    db.session.add(Tattoo(categoria='fineline', imagem='gallery/a.jpg'))
    db.session.commit()
    destino = f'sqlite:///{(tmp_path / "destino.db").as_posix()}'
    db.metadata.create_all(create_engine(destino))
    runner = app.test_cli_runner()
    r = runner.invoke(args=['copiar-dados', '--destino', destino])
    assert r.exit_code == 0, r.output
    with create_engine(destino).connect() as c:
        assert c.execute(text('SELECT categoria FROM tattoos')).scalar() == 'fineline'
        assert c.execute(text("SELECT valor FROM site_config WHERE chave='hero_status'")).scalar() == 'agenda aberta'
        assert c.execute(text('SELECT COUNT(*) FROM admins')).scalar() == 1
    r = runner.invoke(args=['copiar-dados', '--destino', destino])          # não duplica
    assert r.exit_code != 0 and 'não está vazia' in r.output


# ── cron: manter o Supabase ativo ────────────────────────────
def test_cron_desligado_sem_segredo(client):
    assert client.get('/cron/manter-banco').status_code == 404


def test_cron_recusa_sem_autorizacao(app, client):
    app.config['CRON_SECRET'] = 'segredo-do-cron'
    assert client.get('/cron/manter-banco').status_code == 401
    assert client.get('/cron/manter-banco', headers={'Authorization': 'Bearer outro'}).status_code == 401


def test_cron_grava_no_banco_e_limpa_tentativas(app, client):
    app.config['CRON_SECRET'] = 'segredo-do-cron'
    db.session.add_all([Tentativa(chave='login:1', quando=agora_utc() - timedelta(days=2)),
                        Tentativa(chave='login:2', quando=agora_utc())])
    db.session.commit()
    r = client.get('/cron/manter-banco', headers={'Authorization': 'Bearer segredo-do-cron'})
    assert r.status_code == 200 and r.json['ok'] and r.json['tentativas_apagadas'] == 1
    assert r.headers['Cache-Control'] == 'no-store'
    assert db.session.get(SiteConfig, '_cron_ultimo_batimento').valor == r.json['quando']
    assert Tentativa.query.count() == 1


def test_vercel_json_aponta_para_rotas_que_existem(app):
    cfg = json.loads((pathlib.Path(__file__).parent.parent / 'vercel.json').read_text(encoding='utf-8'))
    rotas = {r.rule for r in app.url_map.iter_rules()}
    assert {c['path'] for c in cfg['crons']} <= rotas
    assert cfg['regions'] == ['gru1']                                    # São Paulo


# ── limite de tentativas no banco (vale entre instâncias) ────
def test_bloqueio_de_login_vale_entre_instancias(app):
    a, b = app.test_client(), app.test_client()                         # duas "instâncias"
    for _ in range(5):
        t = token(a.get('/admin/login').get_data(as_text=True))
        a.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': 'errada'})
    t = token(b.get('/admin/login').get_data(as_text=True))
    r = b.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA})
    assert r.status_code == 429


# ── configuração ─────────────────────────────────────────────
def test_opcoes_do_banco():
    from sqlalchemy.pool import NullPool
    assert config.opcoes_motor('postgresql+psycopg://u@h:5432/db', False) == {'pool_pre_ping': True}
    sv = config.opcoes_motor('postgresql+psycopg://u@aws-0.pooler.supabase.com:6543/postgres', True)
    assert sv['poolclass'] is NullPool and sv['connect_args'] == {'prepare_threshold': None}


def test_producao_na_vercel_exige_supabase(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'x' * 40)
    monkeypatch.setenv('DATABASE_URL', 'postgresql://u@h/db')
    monkeypatch.setattr(config, 'NA_VERCEL', True)
    monkeypatch.setattr(config.Producao, 'SECRET_KEY', 'x' * 40)
    monkeypatch.setattr(config.Producao, 'ARMAZENAMENTO', 'local')
    with pytest.raises(RuntimeError, match='Supabase Storage'):
        config.Producao.validar()
    monkeypatch.setattr(config.Producao, 'ARMAZENAMENTO', 'supabase')
    monkeypatch.setattr(config.Producao, 'SUPABASE_URL', SUPABASE)
    monkeypatch.setattr(config.Producao, 'SUPABASE_SERVICE_KEY', '')
    with pytest.raises(RuntimeError, match='SUPABASE_SERVICE_KEY'):
        config.Producao.validar()


def test_supabase_nao_cria_pasta_local(tmp_path):
    pasta = tmp_path / 'nao-deve-existir'
    create_app('teste', ARMAZENAMENTO='supabase', SUPABASE_URL=SUPABASE, UPLOAD_DIR=str(pasta))
    assert not pasta.exists()


def test_arquivos_estaticos_com_cache_de_cdn(client):
    r = client.get('/static/css/base.css')
    assert 's-maxage' in r.headers['Cache-Control']
    r.close()


# ── rewrite da Vercel: o caminho original chega ao Flask ─────
@pytest.mark.parametrize('original, esperado', [
    ('/', 'solicitar orçamento'),
    ('/galeria', 'trabalhos'),
    ('/robots.txt', 'Disallow: /admin'),
])
def test_caminho_original_do_rewrite(app, original, esperado):
    from urllib.parse import quote
    from dan.vercel import CaminhoOriginal
    app.wsgi_app = CaminhoOriginal(app.wsgi_app)
    r = app.test_client().get(f'/api/index?__caminho={quote(original)}')
    assert r.status_code == 200 and esperado in r.get_data(as_text=True)


def test_rewrite_preserva_query_string(app):
    from dan.vercel import CaminhoOriginal
    app.wsgi_app = CaminhoOriginal(app.wsgi_app)
    h = app.test_client().get('/api/index?regiao=M%C3%A3o&__caminho=%2Forcamento').get_data(as_text=True)
    assert 'value="Mão" selected' in h


# ── segurança do rewrite (__caminho) ─────────────────────────
@pytest.fixture
def via_vercel(app):
    """Cliente que passa pelo mesmo middleware usado na Vercel."""
    from dan.vercel import CaminhoOriginal
    app.wsgi_app = CaminhoOriginal(app.wsgi_app)
    return app.test_client()


@pytest.mark.parametrize('rota', ['/admin/', '/admin/orcamentos', '/admin/referencia/orcamentos/' + 'a' * 32 + '.jpg'])
def test_rewrite_nao_contorna_login(via_vercel, rota):
    # mesmo pedindo o admin pelo parâmetro (ou repetindo o parâmetro), o login continua exigido
    for url in (f'/api/index?__caminho={rota}', f'/galeria?__caminho={rota}&__caminho={rota}'):
        r = via_vercel.get(url)
        assert r.status_code == 302 and '/admin/login' in r.location


def test_rewrite_nao_contorna_csrf(via_vercel):
    r = via_vercel.post('/api/index?__caminho=/admin/login', data={'usuario': 'admin', 'senha': SENHA})
    assert r.status_code == 400


@pytest.mark.parametrize('ruim', ['/static/../../.env', '/static/%2e%2e/%2e%2e/.env', '/media/../.env',
                                  '/media/orcamentos/' + 'a' * 32 + '.jpg', '/static/..%5c..%5c.env'])
def test_rewrite_nao_permite_sair_das_pastas(via_vercel, ruim):
    from urllib.parse import quote
    r = via_vercel.get('/api/index?__caminho=' + quote(ruim, safe=''))
    assert r.status_code == 404 and b'SECRET_KEY' not in r.data


@pytest.mark.parametrize('alvo', ['//evil.com', '///evil.com/x', r'/\evil.com', 'https://evil.com/'])
def test_rewrite_nao_vira_redirecionamento_externo(via_vercel, alvo):
    from urllib.parse import quote, urlsplit
    r = via_vercel.get('/api/index?__caminho=' + quote(alvo, safe=''))
    destino = r.headers.get('Location')
    assert destino is None or urlsplit(destino).netloc in ('', 'localhost')


def test_rewrite_sem_injecao_de_cabecalho(via_vercel):
    r = via_vercel.get('/api/index?__caminho=' + '/galeria%0d%0aSet-Cookie:%20x=1')
    assert 'x=1' not in r.headers.get('Set-Cookie', '')
    assert all('\n' not in v and '\r' not in v for _k, v in r.headers.items())


def test_cache_da_cdn_so_sem_parametros(via_vercel):
    # um parâmetro extra não pode gerar uma cópia em cache de conteúdo diferente do endereço pedido
    limpo = via_vercel.get('/api/index?__caminho=/static/css/base.css')
    assert 's-maxage' in limpo.headers['Cache-Control']
    limpo.close()
    sujo = via_vercel.get('/api/index?__caminho=/static/css/base.css&x=1')
    assert 's-maxage' not in sujo.headers.get('Cache-Control', '')
    sujo.close()


def test_create_app_instala_o_middleware_na_vercel(tmp_path):
    # a Vercel pode usar app.py (e não api/index.py) como entrada: a correção vem de create_app
    app = create_app('teste', UPLOAD_DIR=str(tmp_path), CAMINHO_ORIGINAL=True)
    r = app.test_client().get('/api/index?__caminho=/robots.txt')
    assert r.status_code == 200 and 'Disallow: /admin' in r.get_data(as_text=True)


def test_entradas_usam_create_app():
    raiz = pathlib.Path(__file__).parent.parent
    for nome in ('app.py', 'wsgi.py', 'api/index.py'):
        assert 'create_app()' in (raiz / nome).read_text(encoding='utf-8')
