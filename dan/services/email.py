"""Envio de e-mail: aviso de pedido novo para o estúdio e respostas ao cliente.

As credenciais do servidor SMTP ficam no .env (nunca no banco). No admin o estúdio
configura só QUEM recebe os avisos (estúdio → e-mail).
"""
import re
import smtplib
import ssl
import threading
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from flask import current_app
from markupsafe import escape

from . import conteudo

EMAIL_VALIDO = re.compile(r'^[^@\s<>,;"]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$')


class ErroEmail(Exception):
    pass


def email_valido(texto):
    return bool(texto) and len(texto) <= 254 and bool(EMAIL_VALIDO.match(texto))


def lista_emails(texto):
    """'a@x.com, b@y.com' ou um por linha → lista só com os válidos."""
    return [e for e in re.split(r'[\s,;]+', texto or '') if email_valido(e)]


def _linha(texto):
    """Remove quebras de linha (cabeçalhos de e-mail não podem ter)."""
    return re.sub(r'[\r\n]+', ' ', str(texto or '')).strip()


# ── configuração ─────────────────────────────────────────────
def faltando_smtp():
    """Lista das variáveis de ambiente que faltam para enviar e-mail (vazia = pronto)."""
    cfg = current_app.config
    if cfg.get('EMAIL_BACKEND') == 'memoria':
        return []
    return [nome for nome in ('SMTP_HOST', 'SMTP_REMETENTE') if not cfg.get(nome)]


def smtp_configurado():
    return not faltando_smtp()


# ── envio ────────────────────────────────────────────────────
def montar(para, assunto, texto, html=None, responder_para=None, anexos=()):
    cfg = current_app.config
    msg = EmailMessage()
    msg['Subject'] = _linha(assunto)
    msg['From'] = formataddr((_linha(conteudo.obter('estudio_nome') or 'dan.'), cfg['SMTP_REMETENTE']))
    msg['To'] = ', '.join(para)
    if responder_para:
        msg['Reply-To'] = responder_para
    msg['Message-ID'] = make_msgid(domain=cfg['SMTP_REMETENTE'].split('@')[-1])
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype='html')
    for nome, dados, tipo in anexos:
        principal, _, sub = tipo.partition('/')
        msg.add_attachment(dados, maintype=principal, subtype=sub, filename=nome)
    return msg


def enviar(msg):
    """Envia agora. Lança ErroEmail com uma mensagem legível se falhar."""
    cfg = current_app.config
    if cfg.get('EMAIL_BACKEND') == 'memoria':          # testes
        current_app.extensions.setdefault('emails_enviados', []).append(msg)
        return
    falta = faltando_smtp()
    if falta:
        raise ErroEmail('e-mail não configurado no servidor (faltam: ' + ', '.join(falta) + ')')

    host, porta = cfg['SMTP_HOST'], int(cfg['SMTP_PORTA'])
    seguranca = cfg['SMTP_SEGURANCA']
    contexto = ssl.create_default_context()
    try:
        if seguranca == 'ssl':
            servidor = smtplib.SMTP_SSL(host, porta, timeout=20, context=contexto)
        else:
            servidor = smtplib.SMTP(host, porta, timeout=20)
        with servidor:
            if seguranca == 'starttls':
                servidor.starttls(context=contexto)
            if cfg.get('SMTP_USUARIO'):
                servidor.login(cfg['SMTP_USUARIO'], cfg.get('SMTP_SENHA') or '')
            servidor.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise ErroEmail('o servidor de e-mail recusou o usuário/senha (confira SMTP_USUARIO e SMTP_SENHA)')
    except (smtplib.SMTPException, OSError) as e:
        raise ErroEmail(f'falha ao enviar e-mail: {e.__class__.__name__}: {_linha(e)[:200]}')


def enviar_em_segundo_plano(msg):
    """Envia sem atrasar a resposta ao visitante. Falhas vão para o log."""
    app = current_app._get_current_object()
    if not app.config.get('EMAIL_ASSINCRONO', True):
        try:
            enviar(msg)
        except ErroEmail as e:
            app.logger.error('aviso por e-mail não enviado: %s', e)
        return

    def tarefa():
        with app.app_context():
            try:
                enviar(msg)
            except ErroEmail as e:
                app.logger.error('aviso por e-mail não enviado: %s', e)

    threading.Thread(target=tarefa, daemon=True).start()


# ── aviso de pedido novo (para o estúdio) ────────────────────
def notificar_novo_pedido(pedido, link_admin, referencia_bytes=None):
    """Manda o aviso se estiver ligado no admin e houver destinatário. Retorna True se agendou."""
    if not conteudo.obter('notificar_pedidos'):
        return False
    para = lista_emails(conteudo.obter('email_notificacao'))
    if not para or not smtp_configurado():
        return False

    campos = [('Nome', pedido.nome), ('WhatsApp', pedido.whatsapp or '—'),
              ('E-mail', pedido.email or '—'), ('Região', pedido.regiao), ('Estilo', pedido.estilo),
              ('Tamanho', pedido.tamanho),
              ('Idioma', 'inglês' if pedido.idioma == 'en' else 'português')]
    texto = (f'Novo pedido de orçamento #{pedido.id}\n\n'
             + '\n'.join(f'{k}: {v}' for k, v in campos)
             + f'\n\nIdeia:\n{pedido.descricao}\n\nAbrir no painel: {link_admin}\n')
    linhas_html = ''.join(f'<tr><td style="color:#a09c98;padding:2px 12px 2px 0">{escape(k)}</td>'
                          f'<td>{escape(v)}</td></tr>' for k, v in campos)
    html = (f'<div style="font-family:Arial,sans-serif;color:#1c1a18;max-width:560px">'
            f'<h2 style="font-weight:normal">Novo pedido de orçamento #{pedido.id}</h2>'
            f'<table style="font-size:14px">{linhas_html}</table>'
            f'<p style="font-size:14px;white-space:pre-wrap;border-left:2px solid #b39f86;padding-left:10px">'
            f'{escape(pedido.descricao)}</p>'
            f'<p><a href="{escape(link_admin)}" style="color:#9a8870">abrir no painel →</a></p></div>')

    anexos = [(f'referencia-{pedido.id}.jpg', referencia_bytes, 'image/jpeg')] if referencia_bytes else []
    msg = montar(para, f'Novo pedido #{pedido.id} — {pedido.nome}', texto, html,
                 responder_para=pedido.email if email_valido(pedido.email) else None, anexos=anexos)
    enviar_em_segundo_plano(msg)
    return True


# ── resposta ao cliente ──────────────────────────────────────
ASSUNTO_RESPOSTA = {'pt': 'Seu orçamento — {estudio} (pedido #{id})',
                    'en': 'Your quote — {estudio} (request #{id})'}


def responder_cliente(pedido, texto):
    """Envia agora (o admin precisa saber se deu certo). Lança ErroEmail."""
    if not email_valido(pedido.email):
        raise ErroEmail('o cliente não informou um e-mail válido')
    estudio = conteudo.obter('estudio_nome') or 'dan.'
    assunto = ASSUNTO_RESPOSTA.get(pedido.idioma, ASSUNTO_RESPOSTA['pt']).format(estudio=estudio, id=pedido.id)
    contato = conteudo.obter('email_contato')
    html = (f'<div style="font-family:Arial,sans-serif;color:#1c1a18;font-size:15px;'
            f'line-height:1.6;max-width:560px;white-space:pre-wrap">{escape(texto)}</div>')
    msg = montar([pedido.email], assunto, texto, html,
                 responder_para=contato if email_valido(contato) else None)
    enviar(msg)


def enviar_teste(para):
    msg = montar(para, 'Teste de e-mail — painel dan.',
                 'Tudo certo! O site consegue enviar e-mails.\n'
                 'Os avisos de pedidos novos vão chegar neste endereço.')
    enviar(msg)
