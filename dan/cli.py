"""Comandos de terminal: flask --app wsgi <comando>."""
import os

import click
from flask import current_app
from sqlalchemy import create_engine, text

from .extensions import db
from .models import Admin, Orcamento, SiteConfig, Tattoo
from .services import armazenamento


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

    # ── mudança para Vercel + Supabase ───────────────────────
    @app.cli.command('preparar-supabase')
    def preparar_supabase():
        """Cria no Supabase Storage os buckets de imagens (público e privado)."""
        _exigir_supabase()
        for linha in armazenamento.criar_buckets():
            click.echo(linha)

    @app.cli.command('enviar-uploads')
    @click.option('--pasta', default=None, help='pasta local dos uploads (padrão: instance/uploads)')
    def enviar_uploads(pasta):
        """Copia as imagens da pasta local para o Supabase Storage (pode rodar de novo)."""
        _exigir_supabase()
        origem = pasta or os.path.join(current_app.instance_path, 'uploads')
        enviados = 0
        for sub in armazenamento.PASTAS:
            dir_sub = os.path.join(origem, sub)
            if not os.path.isdir(dir_sub):
                continue
            for nome in sorted(os.listdir(dir_sub)):
                if not nome.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    continue
                with open(os.path.join(dir_sub, nome), 'rb') as f:
                    tipo = 'image/png' if nome.lower().endswith('.png') else (
                        'image/webp' if nome.lower().endswith('.webp') else 'image/jpeg')
                    armazenamento.salvar(f'{sub}/{nome}', f.read(), tipo)
                enviados += 1
                click.echo(f'  {sub}/{nome}')
        click.echo(f'{enviados} imagem(ns) enviada(s) para o Supabase')

    @app.cli.command('copiar-dados')
    @click.option('--destino', required=True, help='URL do banco de destino (já com as tabelas: flask db upgrade)')
    @click.option('--sem-pedidos', is_flag=True, help='não copia orçamentos nem respostas')
    def copiar_dados(destino, sem_pedidos):
        """Copia todos os registros do banco atual para outro (ex.: SQLite local → Supabase)."""
        from .config import normalizar_url
        motor = create_engine(normalizar_url(destino))
        pular = {'alembic_version', 'tentativas'}
        if sem_pedidos:
            pular |= {'orcamentos', 'respostas', 'agenda'}
        with motor.begin() as dst:
            for tabela in db.metadata.sorted_tables:
                if tabela.name in pular:
                    continue
                if dst.execute(text(f'SELECT COUNT(*) FROM {tabela.name}')).scalar():
                    raise click.ClickException(f'a tabela {tabela.name} no destino não está vazia — nada foi copiado')
            total = 0
            for tabela in db.metadata.sorted_tables:
                if tabela.name in pular:
                    continue
                linhas = [dict(r._mapping) for r in db.session.execute(tabela.select())]
                if linhas:
                    dst.execute(tabela.insert(), linhas)
                total += len(linhas)
                click.echo(f'  {tabela.name}: {len(linhas)}')
                # PostgreSQL: o contador de ids continua depois do maior id copiado
                if motor.dialect.name == 'postgresql' and 'id' in tabela.c and linhas:
                    dst.execute(text(f"SELECT setval(pg_get_serial_sequence('{tabela.name}', 'id'), "
                                     f"(SELECT MAX(id) FROM {tabela.name}))"))
        click.echo(f'{total} registro(s) copiado(s)')


def _exigir_supabase():
    cfg = current_app.config
    if not (cfg['SUPABASE_URL'] and cfg['SUPABASE_SERVICE_KEY']):
        raise click.ClickException('defina SUPABASE_URL e SUPABASE_SERVICE_KEY no .env')
    cfg['ARMAZENAMENTO'] = 'supabase'
