"""Páginas de erro sem detalhes internos (nada de stack trace para o visitante)."""
from flask import flash, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from ..i18n import traduzir

MENSAGENS = {
    400: 'requisição inválida',
    403: 'acesso negado',
    404: 'página não encontrada',
    405: 'método não permitido',
    413: 'arquivo grande demais',
    429: 'muitas tentativas — aguarde alguns minutos',
    500: 'algo deu errado do nosso lado',
}


def _pagina(codigo, detalhe=None):
    if request.headers.get('X-Requested-With') == 'fetch':
        return jsonify(ok=False, erro=traduzir(detalhe or MENSAGENS.get(codigo, 'erro'))), codigo
    return render_template('erro.html', codigo=codigo,
                           mensagem=MENSAGENS.get(codigo, 'erro'), detalhe=detalhe), codigo


def init_app(app):
    @app.errorhandler(HTTPException)
    def http(e):
        if e.code == 413:
            return muito_grande(e)
        # só a mensagem de 400 é nossa (ex.: CSRF); as padrões do Werkzeug ficam de fora
        detalhe = e.description if e.code == 400 and 'sessão' in (e.description or '') else None
        return _pagina(e.code, detalhe)

    def muito_grande(_e):
        if request.path.startswith('/admin'):
            flash('envio muito grande (máx. 40 MB por vez) — envie as fotos em partes')
            return redirect(url_for('admin.galeria'))
        msg = traduzir('a imagem é muito grande (máx. 10 MB)')
        if request.headers.get('X-Requested-With') == 'fetch':
            return jsonify(ok=False, erros={'referencia': msg}), 413
        return _pagina(413, msg)

    @app.errorhandler(Exception)
    def inesperado(e):
        app.logger.exception('erro não tratado em %s %s', request.method, request.path)
        return _pagina(500)
