"""Comandos de terminal: flask --app wsgi <comando>."""
import click
from flask import current_app

from .extensions import db
from .models import Admin, Orcamento, SiteConfig, Tattoo


def _senha_valida(senha):
    if len(senha) < 10:
        raise click.BadParameter('use ao menos 10 caracteres')
    return senha


def init_app(app):
    @app.cli.command('criar-admin')
    @click.option('--usuario', prompt='usuário')
    @click.password_option('--senha', prompt='senha', confirmation_prompt='confirme a senha')
    def criar_admin(usuario, senha):
        """Cria um administrador (ou troca a senha se ele já existir)."""
        _senha_valida(senha)
        u = Admin.query.filter_by(username=usuario).first()
        if u is None:
            u = Admin(username=usuario)
            db.session.add(u)
            acao = 'criado'
        else:
            acao = 'senha atualizada'
        u.set_password(senha)
        db.session.commit()
        click.echo(f'admin "{usuario}": {acao}')

    @app.cli.command('migrar-uploads')
    def migrar_uploads():
        """Converte caminhos antigos do banco (static/img/uploads) para o formato /media. Pode rodar mais de uma vez."""
        n = 0
        for t in Tattoo.query.all():
            if t.imagem.startswith('img/uploads/'):
                t.imagem = t.imagem[len('img/uploads/'):]
                n += 1
        for o in Orcamento.query.filter(Orcamento.referencia.isnot(None)):
            if '/' not in o.referencia:
                o.referencia = f'orcamentos/{o.referencia}'
                n += 1
        for c in SiteConfig.query.filter(SiteConfig.chave.in_(['hero_imagem', 'sobre_imagem'])):
            if c.valor and c.valor.startswith('img/uploads/'):
                c.valor = c.valor[len('img/uploads/'):]
                n += 1
        db.session.commit()
        click.echo(f'{n} registro(s) atualizado(s). uploads em: {current_app.config["UPLOAD_DIR"]}')
