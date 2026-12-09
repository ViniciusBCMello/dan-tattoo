"""Português / inglês, seletor de bandeiras e ajustes para o Brasil."""
import pathlib
import re
from datetime import datetime
from urllib.parse import unquote

import pytest

from dan import i18n
from dan.extensions import db
from dan.models import Orcamento
from dan.services.orcamentos import numero_internacional
from tests.conftest import FETCH, PEDIDO

RAIZ = pathlib.Path(__file__).resolve().parent.parent / 'dan'
EN = {'Accept-Language': 'en-US,en;q=0.9'}


def test_portugues_e_o_padrao(client):
    h = client.get('/', headers={'Accept-Language': 'pt-BR'}).get_data(as_text=True)
    assert '<html lang="pt-BR">' in h and 'solicitar orçamento' in h


def test_navegador_em_ingles(client):
    h = client.get('/', headers=EN).get_data(as_text=True)
    assert '<html lang="en">' in h and 'request a quote' in h and 'see gallery' in h


def test_seletor_de_bandeiras(client):
    h = client.get('/galeria').get_data(as_text=True)
    assert 'img/bandeiras/br.svg' in h and 'img/bandeiras/us.svg' in h
    r = client.get('/idioma/en?next=/galeria')
    assert r.status_code == 302 and r.location.endswith('/galeria')
    assert 'lang=en' in r.headers['Set-Cookie']
    h = client.get('/galeria').get_data(as_text=True)
    assert '>gallery</h1>' in h and 'aria-current="true"' in h
    client.get('/idioma/pt')
    assert '>galeria</h1>' in client.get('/galeria').get_data(as_text=True)


@pytest.mark.parametrize('alvo', ['https://evil.com', '//evil.com', '/\\evil.com', 'javascript:alert(1)'])
def test_seletor_nao_redireciona_para_fora(client, alvo):
    r = client.get('/idioma/en', query_string={'next': alvo})
    assert r.location.endswith('/'), alvo


def test_codigo_de_idioma_invalido(client):
    r = client.get('/idioma/xx')
    assert 'lang=pt' in r.headers['Set-Cookie']


def test_respostas_variam_por_idioma(client):
    vary = client.get('/').headers['Vary']
    assert 'Cookie' in vary and 'Accept-Language' in vary


def test_formulario_em_ingles(client):
    h = client.get('/orcamento', headers=EN).get_data(as_text=True)
    assert 'tell us your idea' in h and '>Forearm</option>' in h
    assert 'value="Antebraço"' in h            # o valor enviado continua em português
    assert '&#34;nome&#34;: &#34;please enter your name&#34;' in h or 'please enter your name' in h


def test_validacao_em_ingles(client):
    r = client.post('/orcamento', data={'nome': 'A'}, headers={**FETCH, **EN})
    assert r.json['erros']['nome'] == 'please enter your name'


def test_pedido_em_ingles_grava_idioma_e_mensagem_em_ingles(client):
    r = client.post('/orcamento', data=PEDIDO, headers={**FETCH, **EN})
    assert db.session.get(Orcamento, r.json['id']).idioma == 'en'
    texto = unquote(r.json['whatsapp_url'].split('text=')[1])
    assert 'Hi! I just requested a quote' in texto and '*Body area:* Hand' in texto


def test_pedido_em_portugues(client):
    r = client.post('/orcamento', data=PEDIDO, headers=FETCH)
    assert db.session.get(Orcamento, r.json['id']).idioma == 'pt'
    assert '*Região:* Mão' in unquote(r.json['whatsapp_url'])


def test_admin_continua_em_portugues(admin):
    client, _ = admin
    client.get('/idioma/en')
    h = client.get('/admin/').get_data(as_text=True)
    assert 'pedidos novos' in h and '<html lang="pt-BR">' in h


def test_admin_mostra_idioma_e_cumprimenta_em_ingles(admin):
    client, _ = admin
    pid = client.post('/orcamento', data=PEDIDO, headers={**FETCH, **EN}).json['id']
    h = client.get(f'/admin/orcamentos/{pid}').get_data(as_text=True)
    assert 'usou o site em inglês' in h and 'Hi%2C%20Maria' in h


def test_textos_do_admin_em_ingles_com_fallback(admin):
    client, t = admin
    client.post('/admin/conteudo', data={'_csrf': t, 'hero_status': 'Agenda aberta',
                                         'hero_status_en': 'Booking now', 'sobre_texto': 'Bio em português',
                                         'sobre_texto_en': ''})
    client.get('/idioma/en')
    h = client.get('/').get_data(as_text=True)
    assert 'Booking now' in h and 'Agenda aberta' not in h
    assert 'Bio em português' in h               # sem versão em inglês: mostra o português


@pytest.mark.parametrize('digitado, esperado', [
    ('(21) 99999-9999', '5521999999999'),
    ('21 3333-4444', '552133334444'),
    ('55 99999-9999', '5555999999999'),          # DDD 55 (RS), sem código do país
    ('+55 21 99999-9999', '5521999999999'),
    ('+351 928 126 277', '351928126277'),
    ('5521999999999', '5521999999999'),
])
def test_numero_whatsapp_brasileiro(digitado, esperado):
    assert numero_internacional(digitado) == esperado


def test_horario_de_brasilia(app):
    filtro = app.jinja_env.filters['hora_local']
    assert filtro(datetime(2026, 12, 9, 19, 55)) == '09/12/2026 16:55'     # UTC-3


def test_todo_texto_traduzivel_tem_traducao_em_ingles():
    """Falha se alguém usar _('texto novo') sem acrescentar a tradução em dan/i18n.py."""
    padrao = re.compile(r"""_\(\s*'((?:[^'\\]|\\.)+)'""")
    faltando = set()
    arquivos = [p for p in RAIZ.rglob('*') if p.suffix in ('.html', '.py')
                and 'admin' not in p.parts and p.name != 'i18n.py']
    for arq in arquivos:
        for texto in padrao.findall(arq.read_text(encoding='utf-8')):
            if texto not in i18n.EN:
                faltando.add(f'{arq.name}: {texto}')
    # rótulos, opções e nomes passados como variáveis
    from dan.services import inspiracoes, orcamentos
    for texto in (orcamentos.REGIOES + orcamentos.ESTILOS + orcamentos.TAMANHOS
                  + [n for n, _e in inspiracoes.FOTOS.values()]):
        if texto not in i18n.EN:
            faltando.add(f'opção: {texto}')
    assert not faltando, sorted(faltando)
