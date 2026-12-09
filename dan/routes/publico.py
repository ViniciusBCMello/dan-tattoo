"""Páginas públicas: início, galeria, inspirações e arquivos de mídia."""
from flask import Blueprint, abort, current_app, redirect, render_template, request, send_from_directory, url_for

from ..extensions import db
from ..i18n import idioma_atual
from ..models import FaqPergunta, FaqSecao, Tattoo
from ..services import armazenamento
from ..services import inspiracoes as insp

bp = Blueprint('publico', __name__)

# subpastas de UPLOAD_DIR que são públicas. "orcamentos" NÃO está aqui de propósito:
# referências de clientes só saem pela rota protegida do admin.
PASTAS_PUBLICAS = ('gallery', 'site')


def midia(caminho):
    """URL de uma imagem salva no banco: "img/..." é arquivo fixo em /static, o resto é upload em /media."""
    if not caminho:
        return ''
    if caminho.startswith('img/'):
        return url_for('static', filename=caminho)
    if armazenamento.backend() == 'supabase':
        return armazenamento.url_publica(caminho)          # servido direto pela CDN do Supabase
    return url_for('publico.media', caminho=caminho)


@bp.route('/')
def index():
    destaques = (Tattoo.query.filter_by(destaque=True)
                 .order_by(Tattoo.ordem).limit(6).all())
    return render_template('index.html', destaques=destaques)


@bp.route('/galeria')
def galeria():
    categoria = request.args.get('categoria', 'todas')
    q = Tattoo.query.filter_by(visivel=True)     # ocultas não aparecem (mesmo se forem destaque)
    if categoria != 'todas':
        q = q.filter_by(categoria=categoria)
    tattoos = q.order_by(Tattoo.ordem, Tattoo.criado_em.desc()).all()
    categorias = [c for (c,) in db.session.query(Tattoo.categoria).filter(Tattoo.visivel.is_(True))
                  .distinct().order_by(Tattoo.categoria)]
    return render_template('galeria.html', tattoos=tattoos,
                           categorias=categorias, categoria_ativa=categoria)


@bp.app_context_processor
def _menu():
    # o link "dúvidas" só aparece quando o FAQ tem perguntas
    return {'tem_faq': db.session.query(FaqPergunta.id).first() is not None}


@bp.route('/faq')
def faq():
    en = idioma_atual() == 'en'
    secoes = []
    for s in FaqSecao.query.order_by(FaqSecao.ordem, FaqSecao.id):
        perguntas = [((en and q.pergunta_en) or q.pergunta,
                      (en and q.pergunta_en and q.resposta_en) or q.resposta) for q in s.perguntas]
        if perguntas:
            secoes.append(((en and s.titulo_en) or s.titulo, perguntas))
    return render_template('faq.html', secoes=secoes)


@bp.route('/inspiracoes')
def inspiracoes():
    return render_template('inspiracoes.html', inspiracao_items=insp.itens_por_zona())


@bp.route('/media/<path:caminho>')
def media(caminho):
    pasta = caminho.split('/', 1)[0]
    if pasta not in PASTAS_PUBLICAS or caminho.count('/') != 1:
        abort(404)
    if armazenamento.backend() == 'supabase':
        return redirect(armazenamento.url_publica(caminho), 301)
    # send_from_directory bloqueia "../" e caminhos absolutos
    resp = send_from_directory(current_app.config['UPLOAD_DIR'], caminho, max_age=7 * 24 * 3600)
    return resp


@bp.route('/robots.txt')
def robots():
    corpo = 'User-agent: *\nDisallow: /admin\nDisallow: /cron\nDisallow: /media/site/\n'
    return corpo, 200, {'Content-Type': 'text/plain; charset=utf-8'}
