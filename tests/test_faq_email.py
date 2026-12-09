"""FAQ, explicação do orçamento, contato por e-mail, aviso por e-mail, respostas e fotos ocultas."""
from urllib.parse import unquote

import pytest

from dan.extensions import db
from dan.models import FaqPergunta, FaqSecao, Orcamento, Resposta, Tattoo
from dan.services import conteudo
from tests.conftest import FETCH, PEDIDO, jpg

EN = {'Accept-Language': 'en'}


def emails(app):
    return app.extensions.setdefault('emails_enviados', [])


def ligar_avisos(destino='estudio@exemplo.com'):
    conteudo.salvar({'notificar_pedidos': '1', 'email_notificacao': destino})
    db.session.commit()


# ── formulário: contato ──────────────────────────────────────
def test_explicacao_do_orcamento(client):
    h = client.get('/orcamento').get_data(as_text=True)
    assert 'como é feito o orçamento' in h and 'sinal de agendamento' in h
    h = client.get('/orcamento', headers=EN).get_data(as_text=True)
    assert 'how the quote works' in h and 'booking deposit' in h


def test_exige_ao_menos_um_contato(client):
    r = client.post('/orcamento', data={**PEDIDO, 'whatsapp': ''}, headers=FETCH)
    assert r.status_code == 400 and 'contato' in r.json['erros']


def test_so_email_basta(client):
    r = client.post('/orcamento', data={**PEDIDO, 'whatsapp': '', 'email': 'Maria@Exemplo.com '}, headers=FETCH)
    assert r.json['ok']
    p = db.session.get(Orcamento, r.json['id'])
    assert p.whatsapp is None and p.email == 'maria@exemplo.com'
    assert '*E-mail:* maria@exemplo.com' in unquote(r.json['whatsapp_url'])


@pytest.mark.parametrize('ruim', ['maria', 'maria@', 'a@b', 'a b@c.com', 'x@y.com\nBcc: z@w.com'])
def test_email_invalido(client, ruim):
    r = client.post('/orcamento', data={**PEDIDO, 'email': ruim}, headers=FETCH)
    assert r.status_code == 400 and 'email' in r.json['erros']


# ── aviso por e-mail ao estúdio ──────────────────────────────
def test_aviso_de_pedido_novo(app, client):
    ligar_avisos('estudio@exemplo.com, outro@exemplo.com')
    r = client.post('/orcamento', headers=FETCH,
                    data={**PEDIDO, 'email': 'cli@exemplo.com', 'referencia': (jpg(), 'r.jpg')})
    [msg] = emails(app)
    assert msg['To'] == 'estudio@exemplo.com, outro@exemplo.com'
    assert msg['Reply-To'] == 'cli@exemplo.com'
    assert f"#{r.json['id']}" in msg['Subject']
    assert f"/admin/orcamentos/{r.json['id']}" in msg.get_body(('plain',)).get_content()
    assert [a.get_filename() for a in msg.iter_attachments()] == [f"referencia-{r.json['id']}.jpg"]


def test_aviso_escapa_html_do_cliente(app, client):
    ligar_avisos()
    client.post('/orcamento', headers=FETCH, data={**PEDIDO, 'descricao': '<script>alert(1)</script> teia'})
    html = emails(app)[0].get_body(('html',)).get_content()
    assert '<script>' not in html and '&lt;script&gt;' in html


def test_aviso_desligado_ou_sem_destino(app, client):
    client.post('/orcamento', data=PEDIDO, headers=FETCH)          # sem destinatário
    conteudo.salvar({'notificar_pedidos': '', 'email_notificacao': 'a@exemplo.com'})
    db.session.commit()
    client.post('/orcamento', data=PEDIDO, headers=FETCH)          # desligado
    assert emails(app) == []


def test_falha_no_email_nao_perde_o_pedido(app, client, monkeypatch):
    ligar_avisos()
    from dan.services import email as correio

    def quebra(msg):
        raise correio.ErroEmail('servidor fora do ar')
    monkeypatch.setattr(correio, 'enviar', quebra)
    r = client.post('/orcamento', data=PEDIDO, headers=FETCH)
    assert r.json['ok'] and db.session.get(Orcamento, r.json['id'])


def test_admin_configura_email(admin):
    client, t = admin
    h = client.post('/admin/email', data={'_csrf': t, 'notificar_pedidos': '1', 'email_notificacao': 'xx'},
                    follow_redirects=True).get_data(as_text=True)
    assert 'e-mail inválido' in h and conteudo.obter('email_notificacao') == ''
    client.post('/admin/email', data={'_csrf': t, 'email_notificacao': 'dan@exemplo.com'})
    assert conteudo.obter('email_notificacao') == 'dan@exemplo.com'
    assert conteudo.obter('notificar_pedidos') == ''                 # checkbox desmarcado


def test_email_de_teste(app, admin):
    client, t = admin
    ligar_avisos('dan@exemplo.com')
    h = client.post('/admin/email/teste', data={'_csrf': t}, follow_redirects=True).get_data(as_text=True)
    assert 'e-mail de teste enviado' in h and emails(app)[0]['To'] == 'dan@exemplo.com'


def test_sem_smtp_avisa_no_admin(app, admin):
    client, _ = admin
    app.config.update(EMAIL_BACKEND='smtp', SMTP_HOST='', SMTP_REMETENTE='')
    h = client.get('/admin/estudio').get_data(as_text=True)
    assert 'ainda não está ligado' in h and 'SMTP_HOST' in h


# ── responder pelo admin ─────────────────────────────────────
def _pedido(client, **extra):
    return client.post('/orcamento', data={**PEDIDO, **extra}, headers=FETCH).json['id']


def test_responder_por_email(app, admin):
    client, t = admin
    pid = _pedido(client, email='cli@exemplo.com')
    conteudo.salvar({'email_contato': 'dan@exemplo.com'})
    db.session.commit()
    client.post(f'/admin/orcamentos/{pid}/responder', data={'_csrf': t, 'canal': 'email', 'texto': 'Oi Maria!\nValor: R$ 400'})
    [msg] = emails(app)
    assert msg['To'] == 'cli@exemplo.com' and msg['Reply-To'] == 'dan@exemplo.com'
    assert 'Valor: R$ 400' in msg.get_body(('plain',)).get_content()
    p = db.session.get(Orcamento, pid)
    assert p.status == 'analise' and p.respostas[0].enviado
    h = client.get(f'/admin/orcamentos/{pid}').get_data(as_text=True)
    assert 'histórico de respostas' in h and 'Valor: R$ 400' in h


def test_resposta_em_ingles_tem_assunto_em_ingles(app, admin):
    client, t = admin
    pid = client.post('/orcamento', data={**PEDIDO, 'email': 'c@exemplo.com'}, headers={**FETCH, **EN}).json['id']
    client.post(f'/admin/orcamentos/{pid}/responder', data={'_csrf': t, 'canal': 'email', 'texto': 'Hi!'})
    assert emails(app)[0]['Subject'].startswith('Your quote')


def test_falha_ao_responder_fica_registrada(app, admin, monkeypatch):
    client, t = admin
    pid = _pedido(client, email='cli@exemplo.com')
    from dan.services import email as correio

    def quebra(msg):
        raise correio.ErroEmail('senha recusada')
    monkeypatch.setattr(correio, 'enviar', quebra)
    h = client.post(f'/admin/orcamentos/{pid}/responder', data={'_csrf': t, 'canal': 'email', 'texto': 'oi'},
                    follow_redirects=True).get_data(as_text=True)
    assert 'NÃO foi enviado' in h
    r = Resposta.query.one()
    assert not r.enviado and 'senha recusada' in r.erro
    assert db.session.get(Orcamento, pid).status == 'novo'


def test_responder_por_whatsapp(admin):
    client, t = admin
    pid = _pedido(client)
    r = client.post(f'/admin/orcamentos/{pid}/responder', headers=FETCH,
                    data={'_csrf': t, 'canal': 'whatsapp', 'texto': 'Olá! Valor R$ 300'})
    assert r.json['ok'] and r.json['url'].startswith('https://wa.me/5521988887777?text=')
    assert 'Valor R$ 300' in unquote(r.json['url'])
    assert Resposta.query.one().canal == 'whatsapp'


def test_canal_sem_contato_e_recusado(admin):
    client, t = admin
    pid = _pedido(client, whatsapp='', email='so@email.com')
    r = client.post(f'/admin/orcamentos/{pid}/responder', headers=FETCH,
                    data={'_csrf': t, 'canal': 'whatsapp', 'texto': 'oi'})
    assert r.status_code == 400 and Resposta.query.count() == 0
    h = client.get(f'/admin/orcamentos/{pid}').get_data(as_text=True)
    assert 'abrir no whatsapp' not in h and 'enviar por e-mail' in h


def test_responder_exige_login_e_csrf(client, admin):
    c, t = admin
    pid = _pedido(c)
    assert c.post(f'/admin/orcamentos/{pid}/responder', data={'canal': 'whatsapp', 'texto': 'oi'}).status_code == 400


def test_excluir_pedido_apaga_respostas(admin):
    client, t = admin
    pid = _pedido(client)
    client.post(f'/admin/orcamentos/{pid}/responder', data={'_csrf': t, 'canal': 'whatsapp', 'texto': 'oi'})
    client.post(f'/admin/orcamentos/{pid}/excluir', data={'_csrf': t})
    assert Resposta.query.count() == 0


# ── galeria: ocultar ─────────────────────────────────────────
def test_foto_oculta_some_da_galeria_mas_fica_na_capa(admin):
    client, t = admin
    db.session.add_all([Tattoo(categoria='fineline', imagem='gallery/a.jpg', destaque=True, visivel=False),
                        Tattoo(categoria='blackwork', imagem='gallery/b.jpg', destaque=False, visivel=False),
                        Tattoo(categoria='fineline', imagem='gallery/c.jpg')])
    db.session.commit()
    galeria = client.get('/galeria').get_data(as_text=True)
    assert 'gallery/c.jpg' in galeria and 'gallery/a.jpg' not in galeria and 'gallery/b.jpg' not in galeria
    assert 'blackwork' not in galeria                       # categoria só com fotos ocultas some do filtro
    assert 'gallery/a.jpg' in client.get('/').get_data(as_text=True)


def test_admin_alterna_visibilidade(admin):
    client, t = admin
    f = Tattoo(categoria='fineline', imagem='gallery/a.jpg')
    db.session.add(f)
    db.session.commit()
    r = client.post(f'/admin/galeria/{f.id}', data={'_csrf': t, 'acao': 'visivel'}, headers=FETCH)
    assert r.json == {'ok': True, 'destaque': False, 'visivel': False}
    assert 'fora do site' in client.get('/admin/galeria').get_data(as_text=True)
    client.post(f'/admin/galeria/{f.id}', data={'_csrf': t, 'acao': 'visivel'})
    assert db.session.get(Tattoo, f.id).visivel


# ── FAQ ──────────────────────────────────────────────────────
def test_faq_vazio_nao_aparece_no_menu(client):
    assert 'href="/faq"' not in client.get('/').get_data(as_text=True)


def test_faq_crud_e_pagina_publica(admin):
    client, t = admin
    client.post('/admin/faq/secao', data={'_csrf': t, 'titulo': 'cuidados', 'titulo_en': 'aftercare'})
    client.post('/admin/faq/secao', data={'_csrf': t, 'titulo': 'pagamento'})
    s1, s2 = FaqSecao.query.order_by(FaqSecao.ordem).all()
    client.post('/admin/faq/pergunta', data={'_csrf': t, 'secao_id': s1.id, 'pergunta': 'Posso ir à praia?',
                                             'resposta': 'Evite por 15 dias.', 'pergunta_en': 'Can I go to the beach?',
                                             'resposta_en': 'Avoid it for 15 days.'})
    client.post('/admin/faq/pergunta', data={'_csrf': t, 'secao_id': s2.id, 'pergunta': 'Aceita Pix?',
                                             'resposta': 'Sim, *Pix* e cartão.'})

    h = client.get('/faq').get_data(as_text=True)
    assert 'Posso ir à praia?' in h and 'Aceita Pix?' in h and '<em' in h       # texto rico
    assert h.index('cuidados') < h.index('pagamento')
    assert 'href="/faq"' in client.get('/').get_data(as_text=True)

    client.get('/idioma/en')
    h = client.get('/faq').get_data(as_text=True)
    assert 'aftercare' in h and 'Can I go to the beach?' in h
    assert 'pagamento' in h and 'Aceita Pix?' in h                                 # sem inglês: português
    client.get('/idioma/pt')

    # reordenar, editar, mover de seção, excluir
    client.post(f'/admin/faq/secao/{s2.id}', data={'_csrf': t, 'acao': 'subir'})
    assert [s.titulo for s in FaqSecao.query.order_by(FaqSecao.ordem)] == ['pagamento', 'cuidados']
    q = FaqPergunta.query.filter_by(pergunta='Posso ir à praia?').one()
    client.post(f'/admin/faq/pergunta/{q.id}', data={'_csrf': t, 'acao': 'salvar', 'pergunta': 'Praia?',
                                                     'resposta': 'Não.', 'secao_id': s2.id})
    q = db.session.get(FaqPergunta, q.id)
    assert q.pergunta == 'Praia?' and q.secao_id == s2.id and q.pergunta_en is None
    client.post(f'/admin/faq/secao/{s2.id}', data={'_csrf': t, 'acao': 'excluir'})
    assert FaqPergunta.query.count() == 0 and FaqSecao.query.count() == 1


def test_faq_campos_obrigatorios(admin):
    client, t = admin
    client.post('/admin/faq/secao', data={'_csrf': t, 'titulo': '  '})
    assert FaqSecao.query.count() == 0
    client.post('/admin/faq/secao', data={'_csrf': t, 'titulo': 'x'})
    s = FaqSecao.query.one()
    client.post('/admin/faq/pergunta', data={'_csrf': t, 'secao_id': s.id, 'pergunta': 'só pergunta'})
    assert FaqPergunta.query.count() == 0


def test_faq_exemplos_so_com_faq_vazio(admin):
    client, t = admin
    client.post('/admin/faq/exemplos', data={'_csrf': t})
    n = FaqPergunta.query.count()
    assert n > 0
    client.post('/admin/faq/exemplos', data={'_csrf': t})
    assert FaqPergunta.query.count() == n


def test_faq_escapa_html(admin):
    client, t = admin
    client.post('/admin/faq/secao', data={'_csrf': t, 'titulo': 's'})
    s = FaqSecao.query.one()
    client.post('/admin/faq/pergunta', data={'_csrf': t, 'secao_id': s.id, 'pergunta': '<b>x</b>',
                                             'resposta': '<img src=x onerror=alert(1)>'})
    h = client.get('/faq').get_data(as_text=True)
    assert '<img src=x' not in h and '&lt;b&gt;' in h
