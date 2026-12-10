"""Site do estúdio dan. — fábrica da aplicação Flask."""
import logging
import os

from flask import Flask

from . import cli, config, i18n, security
from .extensions import db, login_manager, migrate
from .models import Admin, para_local


def create_app(ambiente=None, **sobrescrever):
    cfg = config.obter(ambiente)
    if hasattr(cfg, 'validar'):
        cfg.validar()                         # produção não sobe com configuração insegura

    app = Flask(__name__, instance_path=config.INSTANCE)
    app.config.from_object(cfg)
    app.config.update(sobrescrever)
    if app.config['ARMAZENAMENTO'] == 'local':
        os.makedirs(app.config['UPLOAD_DIR'], exist_ok=True)

    _configurar_log(app)

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)   # batch: permite ALTER TABLE no SQLite
    login_manager.init_app(app)
    security.init_app(app)
    i18n.init_app(app)

    @login_manager.user_loader
    def carregar_usuario(user_id):
        return db.session.get(Admin, int(user_id))

    from .routes import admin, erros, orcamento, publico, tarefas
    from .routes import manutencao as modo_manutencao
    from .services import conteudo

    app.register_blueprint(publico.bp)
    app.register_blueprint(orcamento.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(tarefas.bp)
    modo_manutencao.init_app(app)
    erros.init_app(app)
    cli.init_app(app)

    # textos/dados editáveis no admin disponíveis em todos os templates
    @app.context_processor
    def _site():
        return {'site': conteudo.obter_tudo(i18n.idioma_atual())}

    app.add_template_filter(conteudo.texto_rico, 'texto_rico')

    @app.template_filter('hora_local')
    def hora_local(dt, formato='%d/%m/%Y %H:%M'):
        return para_local(dt, app.config['FUSO']).strftime(formato) if dt else ''
    app.add_template_global(publico.midia, 'midia')

    if config.NA_VERCEL or app.config.get('CAMINHO_ORIGINAL'):
        # na Vercel o rewrite manda tudo para uma função só; devolve ao Flask o endereço
        # que o visitante abriu. Fica aqui porque a Vercel pode usar app.py como entrada.
        from .vercel import CaminhoOriginal
        app.wsgi_app = CaminhoOriginal(app.wsgi_app)
    return app


def _configurar_log(app):
    if app.debug or app.testing:
        return
    # em produção: logs no stdout, que a plataforma de hospedagem coleta
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    app.logger.handlers[:] = [handler]
    app.logger.setLevel(logging.INFO)
