"""Modo manutenção: tela "nova coleção", cronômetro, desligamento automático e admin."""
from datetime import timedelta

import pytest

from dan.extensions import db
from dan.models import agora_utc, para_local
from dan.services import conteudo, manutencao
from tests.conftest import SENHA, token


def _local(app, delta):
    """Data/hora no fuso do estúdio, no formato do campo datetime-local."""
    return para_local(agora_utc() + delta, app.config['FUSO']).strftime('%Y-%m-%dT%H:%M')


def _configurar(app, **valores):
    conteudo.salvar({k: v for k, v in valores.items()})
    db.session.commit()


@pytest.fixture
def ligada(app):
    manutencao.ligar()
    return app


# ── visitante ────────────────────────────────────────────────
@pytest.mark.parametrize('rota', ['/', '/galeria', '/orcamento', '/faq', '/inspiracoes', '/pagina-que-nao-existe'])
def test_visitante_ve_a_tela_de_manutencao(client, ligada, rota):
    r = client.get(rota)
    h = r.get_data(as_text=True)
    assert r.status_code == 503
    assert 'uma nova' in h and 'está chegando' in h
    assert r.headers['Retry-After'] == '3600'
    assert r.headers['Cache-Control'] == 'no-store'


def test_envio_de_orcamento_tambem_fica_bloqueado(client, ligada):
    assert client.post('/orcamento', data={'nome': 'x'}).status_code == 503


@pytest.mark.parametrize('rota, esperado', [
    ('/admin/login', 200), ('/robots.txt', 200), ('/static/css/manutencao.css', 200), ('/idioma/en', 302),
])
def test_rotas_que_continuam_funcionando(client, ligada, rota, esperado):
    assert client.get(rota).status_code == esperado


def test_cron_continua_funcionando(app, client, ligada):
    app.config['CRON_SECRET'] = 'segredo'
    r = client.get('/cron/manter-banco', headers={'Authorization': 'Bearer segredo'})
    assert r.status_code == 200


def test_desligada_o_site_e_normal(client):
    r = client.get('/')
    assert r.status_code == 200 and 'está chegando' not in r.get_data(as_text=True)


def test_sem_data_mostra_texto_e_nao_mostra_cronometro(client, ligada):
    h = client.get('/').get_data(as_text=True)
    assert 'Estamos selecionando os próximos' in h
    assert 'id="contagem"' not in h and 'manutencao.js' not in h


def test_com_data_mostra_data_e_cronometro(app, client, ligada):
    _configurar(app, manutencao_ate=_local(app, timedelta(days=2, hours=3)))
    r = client.get('/')
    h = r.get_data(as_text=True)
    assert 'id="contagem"' in h and 'manutencao.js' in h
    assert '>02</b>' in h                                   # dias
    assert 'Estamos selecionando' not in h
    assert 0 < int(r.headers['Retry-After']) <= 2 * 86400 + 3 * 3600


def test_data_vencida_sem_auto_mostra_questao_de_instantes(app, client, ligada):
    _configurar(app, manutencao_ate=_local(app, -timedelta(hours=1)), manutencao_auto='')
    r = client.get('/')
    h = r.get_data(as_text=True)
    assert r.status_code == 503
    assert 'é questão de instantes' in h and 'id="contagem"' not in h
    assert '<div id="instantes" hidden' not in h


def test_data_vencida_com_auto_desliga_sozinho(app, client, ligada):
    _configurar(app, manutencao_ate=_local(app, -timedelta(minutes=1)), manutencao_auto='1')
    r = client.get('/')
    assert r.status_code == 200 and 'está chegando' not in r.get_data(as_text=True)
    assert conteudo.obter('manutencao_ativa') == ''        # gravou o desligamento


def test_data_futura_com_auto_continua_ligada(app, client, ligada):
    _configurar(app, manutencao_ate=_local(app, timedelta(hours=1)), manutencao_auto='1')
    h = client.get('/').get_data(as_text=True)
    assert 'data-auto="1"' in h


def test_tela_em_ingles(app, client, ligada):
    _configurar(app, manutencao_ate=_local(app, timedelta(days=1)))
    client.set_cookie('lang', 'en')
    h = client.get('/').get_data(as_text=True)
    assert 'is on its way' in h and 'coming soon' in h and 'days' in h


def test_titulo_editado_e_escapado(app, client, ligada):
    _configurar(app, manutencao_titulo='<script>x</script> *novidade*')
    h = client.get('/').get_data(as_text=True)
    assert '<script>x</script>' not in h and '&lt;script&gt;' in h and 'novidade</em>' in h


# ── admin ────────────────────────────────────────────────────
def test_admin_logado_ve_o_site_normal_com_faixa(admin, ligada):
    c, _t = admin
    r = c.get('/')
    h = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'site em manutenção para os visitantes' in h and 'class="com-faixa"' in h


def test_visitante_nao_ve_a_faixa(client):
    assert 'faixa-manut"' not in client.get('/').get_data(as_text=True)


def test_admin_liga_com_data_e_textos(app, admin, client):
    c, t = admin
    ate = _local(app, timedelta(days=3))
    r = c.post('/admin/manutencao', data={
        '_csrf': t, 'manutencao_ativa': '1', 'manutencao_ate': ate, 'manutencao_auto': '1',
        'manutencao_titulo': 'coleção *outono*', 'manutencao_texto': '', 'manutencao_titulo_en': '',
        'manutencao_texto_en': ''})
    assert r.status_code == 302 and r.location.endswith('#manutencao')
    assert conteudo.obter('manutencao_ativa') == '1' and conteudo.obter('manutencao_desde')
    assert conteudo.obter('manutencao_ate') == ate and conteudo.obter('manutencao_auto') == '1'
    assert conteudo.obter('manutencao_texto') == conteudo.PADROES['manutencao_texto']   # vazio volta ao padrão
    painel = c.get('/admin/estudio').get_data(as_text=True)
    assert 'o site está em manutenção para os visitantes' in painel and 'em manutenção</a>' in painel
    # depois de sair, o visitante comum vê a tela
    c.post('/admin/sair', data={'_csrf': t})
    assert 'outono' in c.get('/').get_data(as_text=True)


def test_admin_recusa_auto_com_data_passada(app, admin):
    c, t = admin
    c.post('/admin/manutencao', data={'_csrf': t, 'manutencao_ativa': '1', 'manutencao_auto': '1',
                                      'manutencao_ate': _local(app, -timedelta(hours=2))})
    assert conteudo.obter('manutencao_ativa') == ''
    assert 'a data de volta já passou' in c.get('/admin/estudio').get_data(as_text=True)


def test_admin_recusa_data_invalida(admin):
    c, t = admin
    c.post('/admin/manutencao', data={'_csrf': t, 'manutencao_ativa': '1', 'manutencao_ate': 'amanhã'})
    assert conteudo.obter('manutencao_ativa') == ''


def test_desligar_pela_faixa_volta_para_a_pagina(admin, ligada):
    c, t = admin
    r = c.post('/admin/manutencao', data={'_csrf': t, 'acao': 'desligar', 'next': '/galeria'})
    assert r.status_code == 302 and r.location.endswith('/galeria')
    assert conteudo.obter('manutencao_ativa') == ''


def test_desligar_nao_redireciona_para_fora(admin, ligada):
    c, t = admin
    r = c.post('/admin/manutencao', data={'_csrf': t, 'acao': 'desligar', 'next': '//evil.com'})
    assert 'evil.com' not in r.location


def test_manutencao_exige_login_e_csrf(app, client):
    r = client.post('/admin/manutencao', data={'manutencao_ativa': '1'})
    assert r.status_code in (302, 400) and conteudo.obter('manutencao_ativa') == ''
    t = token(client.get('/admin/login').get_data(as_text=True))
    client.post('/admin/login', data={'_csrf': t, 'usuario': 'admin', 'senha': SENHA})
    assert client.post('/admin/manutencao', data={'manutencao_ativa': '1'}).status_code == 400
    assert conteudo.obter('manutencao_ativa') == ''


def test_previa_so_para_admin(admin, client):
    c, _t = admin
    r = c.get('/admin/manutencao/previa')
    assert r.status_code == 200 and 'está chegando' in r.get_data(as_text=True) and 'prévia' in r.get_data(as_text=True)


def test_previa_exige_login(app):
    r = app.test_client().get('/admin/manutencao/previa')
    assert r.status_code == 302 and '/admin/login' in r.location
