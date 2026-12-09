"""Tarefas agendadas (Vercel Cron).

/cron/manter-banco roda uma vez por dia (veja vercel.json). Ela grava um registro no banco
para o projeto gratuito do Supabase não ser pausado por falta de uso, e aproveita para
apagar registros antigos do limite de tentativas.

Proteção: a Vercel envia "Authorization: Bearer <CRON_SECRET>". Sem CRON_SECRET definido,
a rota nem existe (404).
"""
import hmac

from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy import text

from ..extensions import db
from ..models import SiteConfig, agora_utc
from ..security import limitador

bp = Blueprint('tarefas', __name__, url_prefix='/cron')

CHAVE_BATIMENTO = '_cron_ultimo_batimento'     # fica em site_config; o admin não mostra


def _autorizado():
    segredo = current_app.config.get('CRON_SECRET') or ''
    if not segredo:
        abort(404)
    enviado = request.headers.get('Authorization', '')
    return hmac.compare_digest(enviado.encode(), f'Bearer {segredo}'.encode())


@bp.route('/manter-banco')
def manter_banco():
    if not _autorizado():
        current_app.logger.warning('chamada não autorizada em /cron/manter-banco')
        abort(401)

    db.session.execute(text('SELECT 1'))
    agora = agora_utc().isoformat(timespec='seconds')
    registro = db.session.get(SiteConfig, CHAVE_BATIMENTO)
    if registro is None:
        db.session.add(SiteConfig(chave=CHAVE_BATIMENTO, valor=agora))
    else:
        registro.valor = agora
    db.session.commit()
    apagadas = limitador.limpar_antigas()

    current_app.logger.info('cron manter-banco: ok (%s tentativas antigas apagadas)', apagadas)
    resp = jsonify(ok=True, quando=agora, tentativas_apagadas=apagadas)
    resp.headers['Cache-Control'] = 'no-store'
    return resp
