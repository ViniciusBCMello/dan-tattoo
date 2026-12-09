"""Formulário público de orçamento (fase 3) e base da agenda (fase 3.4)."""
import os

from flask import (Blueprint, abort, current_app, jsonify, redirect,
                   render_template, request, url_for)

from ..extensions import db
from ..i18n import _, idioma_atual
from ..models import Orcamento
from ..security import ip_cliente, limitador
from ..services import conteudo, imagens
from ..services import email as correio
from ..services import orcamentos as orc

bp = Blueprint('orcamento', __name__)


def quer_json():
    return request.headers.get('X-Requested-With') == 'fetch'


def render_form(dados=None, erros=None, status=200):
    return render_template('orcamento.html',
                           regioes=orc.REGIOES, estilos=orc.ESTILOS, tamanhos=orc.TAMANHOS,
                           dados=dados or {}, erros=erros or {}), status


def whatsapp_estudio():
    """Número definido no admin; se vazio, o do .env."""
    return conteudo.obter('whatsapp') or current_app.config['STUDIO_WHATSAPP']


def _responder_erro(dados, erros, status):
    if quer_json():
        return jsonify(ok=False, erros=erros), status
    return render_form(dados, erros, status)


@bp.route('/orcamento', methods=['GET', 'POST'])
def formulario():
    if request.method == 'GET':
        # pré-preenchimento vindo de /inspiracoes ("quero esta")
        dados = {
            'regiao': orc.casar_opcao(request.args.get('regiao'), orc.REGIOES),
            'estilo': orc.casar_opcao(request.args.get('estilo'), orc.ESTILOS),
        }
        return render_form(dados)

    # honeypot anti-spam: campo invisível que só robôs preenchem
    if request.form.get('site'):
        return jsonify(ok=True, whatsapp_url=None) if quer_json() else redirect(url_for('.formulario'))

    maximo, janela = current_app.config['LIMITE_ORCAMENTO']
    chave = f'orcamento:{ip_cliente()}'
    if limitador.excedido(chave, maximo, janela):
        msg = {'form': _('muitos pedidos em pouco tempo. tente de novo em alguns minutos.')}
        return _responder_erro(dict(request.form), msg, 429)

    dados, erros = orc.validar(request.form)

    referencia = None
    if not erros:
        try:
            referencia = imagens.salvar_imagem(request.files.get('referencia'),
                                               'orcamentos', orc.MAX_LADO_REFERENCIA)
        except imagens.ImagemInvalida as e:
            erros['referencia'] = str(e)

    if erros:
        return _responder_erro(dados, erros, 400)

    pedido = Orcamento(**dados, referencia=referencia, status='novo', idioma=idioma_atual())
    db.session.add(pedido)
    db.session.commit()
    limitador.registrar(chave, janela)
    current_app.logger.info('novo orçamento #%s', pedido.id)
    _avisar_estudio(pedido)

    wa_url = orc.link_whatsapp(whatsapp_estudio(), pedido)
    if quer_json():
        return jsonify(ok=True, id=pedido.id, whatsapp_url=wa_url)
    return render_template('orcamento_enviado.html', pedido=pedido, whatsapp_url=wa_url)


def _avisar_estudio(pedido):
    """Aviso por e-mail para o estúdio. Uma falha aqui nunca impede o pedido de ser salvo."""
    base = current_app.config['SITE_URL']
    caminho = url_for('admin.orcamento_ver', id=pedido.id)
    link = base + caminho if base else url_for('admin.orcamento_ver', id=pedido.id, _external=True)
    ref = None
    if pedido.referencia:
        try:
            with open(os.path.join(current_app.config['UPLOAD_DIR'], pedido.referencia), 'rb') as f:
                ref = f.read()
        except OSError:
            pass
    try:
        correio.notificar_novo_pedido(pedido, link, ref)
    except Exception:                                   # noqa: BLE001 — o pedido já está salvo
        current_app.logger.exception('falha ao preparar o aviso do pedido #%s', pedido.id)


# ── agenda (fase 3.4) — rota criada, mas desligada até a fase 5 ──
@bp.route('/agenda')
def agenda():
    if not current_app.config['AGENDA_ATIVA']:
        abort(404)
    return jsonify([])
