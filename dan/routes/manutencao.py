"""Modo manutenção: bloqueia o site público com a tela "nova coleção".

Continuam funcionando: o painel admin (e o login), o cron, a troca de idioma, os arquivos
estáticos e o robots.txt. O admin logado vê o site normal, com uma faixa de aviso no topo.
"""
from flask import g, make_response, render_template, request
from flask_login import current_user

from ..models import para_local
from ..services import manutencao

BLUEPRINTS_LIVRES = {'admin', 'tarefas', 'idioma'}
ROTAS_LIVRES = {'static', 'publico.robots', 'publico.media'}


def pagina(est, previa=False):
    """Tela de manutenção (também usada na prévia do admin)."""
    from flask import current_app
    restante = est.segundos_restantes()
    local = para_local(est.ate, current_app.config['FUSO']) if est.ate else None
    html = render_template('manutencao.html', est=est, local=local, restante=restante,
                           alvo_ms=int((restante or 0) * 1000), previa=previa)
    resp = make_response(html, 200 if previa else 503)
    # 503 + Retry-After: o Google entende como parada temporária e não tira o site das buscas
    if not previa:
        resp.headers['Retry-After'] = str(restante if restante else 3600)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


def init_app(app):
    @app.before_request
    def _manutencao():
        g.manutencao_aviso = False
        if request.blueprint in BLUEPRINTS_LIVRES or request.endpoint in ROTAS_LIVRES:
            return None
        est = manutencao.estado()
        if not est.ativa:
            return None
        if current_user.is_authenticated:
            g.manutencao_aviso = True        # admin vê o site normal, com a faixa no topo
            return None
        return pagina(est)

    @app.context_processor
    def _aviso():
        return {'manutencao_aviso': g.get('manutencao_aviso', False)}
