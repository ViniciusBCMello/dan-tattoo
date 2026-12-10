"""Painel de administração (/admin): login, painel, orçamentos, galeria, textos e estúdio."""
from datetime import timedelta
from urllib.parse import quote

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import (Admin, FaqPergunta, FaqSecao, Orcamento, Resposta, Tattoo, agora_utc,
                      inicio_do_dia_utc)
from ..security import checar_csrf, destino_seguro, ip_cliente, limitador
from ..services import armazenamento, conteudo, imagens
from ..services import email as correio
from ..services import manutencao
from ..services import orcamentos as orc

bp = Blueprint('admin', __name__, url_prefix='/admin')

STATUS = [('novo', 'novo'), ('analise', 'em análise'),
          ('aprovado', 'aprovado'), ('recusado', 'recusado')]
STATUS_NOMES = dict(STATUS)
MIN_SENHA = 10                          # mesmo mínimo do comando criar-admin
MAX_LADO_GALERIA = 2000
ROTAS_LIVRES = {'admin.login'}          # únicas rotas do admin acessíveis sem login
# hash usado quando o usuário não existe, para o tempo de resposta não revelar quem existe
_HASH_FALSO = generate_password_hash('senha-que-nao-existe')


@bp.before_request
def _proteger():
    """Defesa em profundidade: todo o /admin exige login (além do @login_required) e CSRF."""
    checar_csrf()
    if request.endpoint not in ROTAS_LIVRES and not current_user.is_authenticated:
        return current_app.login_manager.unauthorized()


@bp.context_processor
def _injetar():
    extras = {'STATUS_NOMES': STATUS_NOMES}
    if current_user.is_authenticated:
        extras['qtd_novos'] = Orcamento.query.filter_by(status='novo').count()
        extras['em_manutencao'] = manutencao.estado().ativa
    return extras


# ── 4.1 login ────────────────────────────────────────────────


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin.dashboard'))

    erro = None
    maximo, janela = current_app.config['LIMITE_LOGIN']
    chave = f'login:{ip_cliente()}'
    if request.method == 'POST':
        if limitador.excedido(chave, maximo, janela):
            erro = 'muitas tentativas. aguarde alguns minutos.'
            current_app.logger.warning('login bloqueado para %s', ip_cliente())
            return render_template('admin/login.html', erro=erro), 429
        usuario = (request.form.get('usuario') or '').strip()
        senha = request.form.get('senha') or ''
        u = Admin.query.filter_by(username=usuario).first()
        if u is None:
            check_password_hash(_HASH_FALSO, senha)
        elif u.check_password(senha):
            limitador.zerar(chave)
            session.clear()                          # evita fixação de sessão
            session['senha_fraca'] = len(senha) < MIN_SENHA   # aviso no painel até trocar
            login_user(u, remember=bool(request.form.get('lembrar')),
                       duration=timedelta(seconds=current_app.config['REMEMBER_COOKIE_DURATION']))
            current_app.logger.info('login de %s', u.username)
            return redirect(destino_seguro(request.args.get('next'))
                            or url_for('admin.dashboard'))
        limitador.registrar(chave, janela)
        current_app.logger.warning('falha de login (%r) de %s', usuario[:40], ip_cliente())
        erro = 'usuário ou senha incorretos'
    return render_template('admin/login.html', erro=erro), (401 if erro else 200)


@bp.route('/sair', methods=['POST'])
@login_required
def sair():
    logout_user()
    session.clear()
    return redirect(url_for('admin.login'))


# ── 4.2 dashboard ────────────────────────────────────────────
@bp.route('/')
@login_required
def dashboard():
    hoje = inicio_do_dia_utc(current_app.config['FUSO'])   # meia-noite em Brasília
    cards = {
        'novos': Orcamento.query.filter_by(status='novo').count(),
        'hoje': Orcamento.query.filter(Orcamento.criado_em >= hoje).count(),
        'semana': Orcamento.query.filter(Orcamento.criado_em >= hoje - timedelta(days=6)).count(),
        'fotos': Tattoo.query.filter_by(visivel=True).count(),
        'destaques': Tattoo.query.filter_by(destaque=True).count(),
    }
    ultimos = Orcamento.query.order_by(Orcamento.criado_em.desc()).limit(5).all()

    # feed: últimos pedidos e últimas fotos, misturados por data
    feed = [{'quando': o.criado_em, 'texto': f'novo pedido de {o.nome}',
             'url': url_for('admin.orcamento_ver', id=o.id)} for o in ultimos]
    for t in Tattoo.query.order_by(Tattoo.criado_em.desc()).limit(5):
        feed.append({'quando': t.criado_em, 'texto': f'foto adicionada · {t.categoria}',
                     'url': url_for('admin.galeria')})
    feed = sorted((f for f in feed if f['quando']), key=lambda f: f['quando'], reverse=True)[:8]

    senha_fraca = session.get('senha_fraca', False)
    return render_template('admin/dashboard.html', cards=cards, ultimos=ultimos,
                           feed=feed, senha_fraca=senha_fraca)


# ── 4.4 orçamentos ───────────────────────────────────────────
@bp.route('/orcamentos')
@login_required
def orcamentos():
    status = request.args.get('status', 'todos')
    q = Orcamento.query
    if status in STATUS_NOMES:
        q = q.filter_by(status=status)
    pedidos = q.order_by(Orcamento.criado_em.desc()).all()
    contagem = dict(db.session.query(Orcamento.status, func.count()).group_by(Orcamento.status).all())
    contagem['todos'] = sum(contagem.values())
    return render_template('admin/orcamentos.html', pedidos=pedidos,
                           status_ativo=status, contagem=contagem, STATUS=STATUS)


def _saudacao(pedido):
    """Primeira linha da conversa, no idioma em que o cliente usou o site."""
    primeiro_nome = pedido.nome.split()[0]
    if pedido.idioma == 'en':
        return f"Hi, {primeiro_nome}! This is dan. studio, about your quote request #{pedido.id}."
    return f'Olá, {primeiro_nome}! Aqui é do estúdio dan. sobre o seu pedido de orçamento #{pedido.id}.'


def _link_cliente(pedido, texto=None):
    """Abre conversa no WhatsApp do cliente (None se ele não deixou WhatsApp)."""
    if not pedido.whatsapp:
        return None
    texto = texto or _saudacao(pedido)
    return f'https://wa.me/{orc.numero_internacional(pedido.whatsapp)}?text={quote(texto)}'


@bp.route('/orcamentos/<int:id>', methods=['GET', 'POST'])
@login_required
def orcamento_ver(id):
    pedido = db.session.get(Orcamento, id) or abort(404)
    if request.method == 'POST':
        novo = request.form.get('status')
        if novo in STATUS_NOMES:
            pedido.status = novo
        pedido.nota_interna = (request.form.get('nota_interna') or '').strip()[:5000] or None
        db.session.commit()
        if request.headers.get('X-Requested-With') == 'fetch':
            return jsonify(ok=True, status=pedido.status)
        flash('pedido atualizado')
        return redirect(url_for('admin.orcamento_ver', id=id))
    return render_template('admin/orcamento.html', p=pedido, STATUS=STATUS,
                           link_cliente=_link_cliente(pedido), saudacao=_saudacao(pedido),
                           link_resposta=_link_cliente, email_pronto=correio.smtp_configurado())


@bp.route('/orcamentos/<int:id>/responder', methods=['POST'])
@login_required
def orcamento_responder(id):
    """Responde ao cliente por e-mail (enviado pelo site) ou WhatsApp (abre a conversa pronta)."""
    pedido = db.session.get(Orcamento, id) or abort(404)
    canal = request.form.get('canal')
    texto = (request.form.get('texto') or '').strip()[:5000]
    via_fetch = request.headers.get('X-Requested-With') == 'fetch'

    def falhar(msg):
        if via_fetch:
            return jsonify(ok=False, erro=msg), 400
        flash(msg)
        return redirect(url_for('admin.orcamento_ver', id=id) + '#responder')

    if len(texto) < 2:
        return falhar('escreva a mensagem antes de enviar')
    if canal == 'email' and not pedido.email:
        return falhar('o cliente não deixou e-mail')
    if canal == 'whatsapp' and not pedido.whatsapp:
        return falhar('o cliente não deixou WhatsApp')
    if canal not in ('email', 'whatsapp'):
        abort(400)

    resposta = Resposta(orcamento=pedido, canal=canal, texto=texto, enviado=True)
    db.session.add(resposta)
    if canal == 'email':
        try:
            correio.responder_cliente(pedido, texto)
        except correio.ErroEmail as e:
            resposta.enviado, resposta.erro = False, str(e)[:300]
    if pedido.status == 'novo' and resposta.enviado:
        pedido.status = 'analise'
    db.session.commit()

    if canal == 'whatsapp':
        url = _link_cliente(pedido, texto)
        if via_fetch:
            return jsonify(ok=True, url=url)
        flash('mensagem registrada — toque em "abrir no WhatsApp" no histórico para enviar')
    elif resposta.enviado:
        current_app.logger.info('resposta por e-mail ao pedido #%s', id)
        flash(f'e-mail enviado para {pedido.email}')
    else:
        current_app.logger.error('resposta ao pedido #%s não enviada: %s', id, resposta.erro)
        flash(f'o e-mail NÃO foi enviado: {resposta.erro}. a mensagem ficou salva no histórico.')
    if via_fetch:
        return jsonify(ok=resposta.enviado, erro=resposta.erro)
    return redirect(url_for('admin.orcamento_ver', id=id) + '#historico')


@bp.route('/orcamentos/<int:id>/excluir', methods=['POST'])
@login_required
def orcamento_excluir(id):
    pedido = db.session.get(Orcamento, id) or abort(404)
    referencia = pedido.referencia
    for ag in pedido.agendamentos:
        db.session.delete(ag)
    db.session.delete(pedido)
    db.session.commit()
    imagens.apagar(referencia)
    flash(f'pedido #{id} excluído')
    return redirect(url_for('admin.orcamentos'))


@bp.route('/referencia/<path:caminho>')
@login_required
def referencia(caminho):
    """Serve a imagem de referência do cliente — só para o admin logado."""
    pasta, _, nome = caminho.rpartition('/')
    if pasta != 'orcamentos' or not imagens.NOME_GERADO.match(nome):
        abort(404)
    dados = armazenamento.ler(caminho)
    if dados is None:
        abort(404)
    resp = current_app.response_class(dados, mimetype='image/jpeg')
    resp.headers['Cache-Control'] = 'private, max-age=3600'
    return resp


# ── 4.3 galeria ──────────────────────────────────────────────
@bp.route('/galeria')
@login_required
def galeria():
    fotos = Tattoo.query.order_by(Tattoo.ordem, Tattoo.criado_em.desc()).all()
    cats = conteudo.categorias()
    # categorias já usadas em fotos, mesmo que tenham saído da lista
    for t in fotos:
        if t.categoria not in cats:
            cats.append(t.categoria)
    return render_template('admin/galeria.html', fotos=fotos, categorias=cats)


@bp.route('/galeria/enviar', methods=['POST'])
@login_required
def galeria_enviar():
    categoria = (request.form.get('categoria') or '').strip()
    destaque = bool(request.form.get('destaque'))
    arquivos = [f for f in request.files.getlist('fotos') if f and f.filename]
    erro = ('escolha a categoria das fotos' if not categoria
            else 'selecione ao menos uma foto' if not arquivos else None)
    if erro:
        if request.headers.get('X-Requested-With') == 'fetch':
            return jsonify(ok=False, enviadas=0, falhas=[erro]), 400
        flash(erro)
        return redirect(url_for('admin.galeria'))

    # novas fotos entram no topo da galeria
    menor = db.session.query(func.min(Tattoo.ordem)).scalar() or 0
    enviadas, falhas = 0, []
    for i, arq in enumerate(arquivos):
        try:
            caminho = imagens.salvar_imagem(arq, 'gallery', MAX_LADO_GALERIA)
        except imagens.ImagemInvalida as e:
            falhas.append(f'{arq.filename}: {e}')
            continue
        db.session.add(Tattoo(
            titulo=(request.form.get('titulo') or '').strip()[:120] or None,
            categoria=categoria, destaque=destaque,
            imagem=caminho,
            ordem=menor - len(arquivos) + i,
        ))
        enviadas += 1
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'fetch':
        return jsonify(ok=not falhas, enviadas=enviadas, falhas=falhas)
    if enviadas:
        flash(f'{enviadas} foto(s) publicada(s) na galeria')
    for f in falhas:
        flash(f)
    return redirect(url_for('admin.galeria'))


@bp.route('/galeria/<int:id>', methods=['POST'])
@login_required
def galeria_editar(id):
    t = db.session.get(Tattoo, id) or abort(404)
    acao = request.form.get('acao')

    if acao == 'excluir':
        imagem = t.imagem
        db.session.delete(t)
        db.session.commit()
        # só apaga o arquivo se nenhuma outra foto usa o mesmo arquivo
        if not Tattoo.query.filter_by(imagem=imagem).count():
            imagens.apagar(imagem)
        flash('foto removida')
        return redirect(url_for('admin.galeria'))

    if acao == 'destaque':
        t.destaque = not t.destaque
    elif acao == 'visivel':
        t.visivel = not t.visivel
    elif acao in ('subir', 'descer'):
        fotos = Tattoo.query.order_by(Tattoo.ordem, Tattoo.criado_em.desc()).all()
        i = fotos.index(t)
        j = i - 1 if acao == 'subir' else i + 1
        if 0 <= j < len(fotos):
            fotos[i], fotos[j] = fotos[j], fotos[i]
            for n, f in enumerate(fotos):            # renumera tudo: ordem sem empates
                f.ordem = n
    else:
        t.titulo = (request.form.get('titulo') or '').strip()[:120] or None
        cat = (request.form.get('categoria') or '').strip()
        if cat:
            t.categoria = cat
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'fetch':
        return jsonify(ok=True, destaque=t.destaque, visivel=t.visivel)
    return redirect(url_for('admin.galeria') + f'#foto-{t.id}')


# ── 4.5 conteúdo do site ─────────────────────────────────────
def _form_config(campos, chaves_imagem=()):
    if request.method == 'POST':
        conteudo.salvar({k: (request.form.get(k) or '').strip() for k in campos})
        for chave in chaves_imagem:
            if request.form.get(f'{chave}__remover'):
                antigo = conteudo.obter(chave)
                conteudo.salvar({chave: conteudo.PADROES[chave]})
                imagens.apagar(antigo)
                continue
            arq = request.files.get(chave)
            if arq and arq.filename:
                try:
                    caminho = imagens.salvar_imagem(arq, 'site', MAX_LADO_GALERIA)
                except imagens.ImagemInvalida as e:
                    flash(f'{conteudo.IMAGENS[chave][0]}: {e}')
                    continue
                antigo = conteudo.obter(chave)
                conteudo.salvar({chave: caminho})
                imagens.apagar(antigo)
        db.session.commit()
        flash('alterações salvas')
        return True
    return False


@bp.route('/conteudo', methods=['GET', 'POST'])
@login_required
def conteudo_site():
    if _form_config(conteudo.CAMPOS_CONTEUDO, conteudo.IMAGENS):
        return redirect(url_for('admin.conteudo_site'))
    return render_template('admin/conteudo.html', campos=conteudo.CAMPOS_CONTEUDO,
                           imagens=conteudo.IMAGENS, valores=conteudo.obter_tudo())


# ── 4.6 estúdio + senha ──────────────────────────────────────
@bp.route('/estudio', methods=['GET', 'POST'])
@login_required
def estudio():
    if request.method == 'POST' and request.form.get('whatsapp'):
        dig = orc.so_digitos(request.form['whatsapp'])
        if not 8 <= len(dig) <= 15:
            flash('WhatsApp inválido: use DDD + número, ex. (21) 99999-9999, ou o código do país, ex. +55 21 99999-9999')
            return redirect(url_for('admin.estudio'))
    if _form_config(conteudo.CAMPOS_ESTUDIO):
        return redirect(url_for('admin.estudio'))
    return render_template('admin/estudio.html', campos=conteudo.CAMPOS_ESTUDIO,
                           campos_email=conteudo.CAMPOS_EMAIL,
                           valores=conteudo.obter_tudo(),
                           whatsapp_env=current_app.config['STUDIO_WHATSAPP'],
                           smtp_falta=correio.faltando_smtp(),
                           campos_manut=conteudo.CAMPOS_MANUTENCAO,
                           manut=manutencao.estado(), manut_desde=manutencao.ligada_desde())


@bp.route('/email', methods=['POST'])
@login_required
def email_config():
    invalidos = [e for e in (request.form.get('email_notificacao') or '').replace(',', ' ').replace(';', ' ').split()
                 if not correio.email_valido(e)]
    contato = (request.form.get('email_contato') or '').strip()
    if invalidos:
        flash('e-mail inválido: ' + ', '.join(invalidos[:3]))
    elif contato and not correio.email_valido(contato):
        flash('o e-mail para o cliente responder é inválido')
    else:
        _form_config(conteudo.CAMPOS_EMAIL)
    return redirect(url_for('admin.estudio') + '#email')


@bp.route('/email/teste', methods=['POST'])
@login_required
def email_teste():
    para = correio.lista_emails(conteudo.obter('email_notificacao'))
    if not para:
        flash('cadastre antes o e-mail que recebe os avisos')
    else:
        try:
            correio.enviar_teste(para)
            flash('e-mail de teste enviado para ' + ', '.join(para) + ' — confira a caixa de entrada (e o spam)')
        except correio.ErroEmail as e:
            flash(f'o teste falhou: {e}')
    return redirect(url_for('admin.estudio') + '#email')


# ── manutenção ("nova coleção") ──────────────────────────────
@bp.route('/manutencao', methods=['POST'])
@login_required
def manutencao_config():
    volta = url_for('admin.estudio') + '#manutencao'
    if request.form.get('acao') == 'desligar':          # atalho da faixa no site
        manutencao.desligar()
        flash('manutenção desligada — o site voltou ao normal para todos')
        return redirect(destino_seguro(request.form.get('next')) or volta)

    f = request.form
    ativa, auto = bool(f.get('manutencao_ativa')), bool(f.get('manutencao_auto'))
    ate_txt = (f.get('manutencao_ate') or '').strip()[:16]
    ate = manutencao.ler_data_local(ate_txt, current_app.config['FUSO'])
    if ate_txt and ate is None:
        flash('data de volta inválida')
        return redirect(volta)
    if ativa and auto and ate and ate <= agora_utc():
        flash('a data de volta já passou: escolha uma data futura ou desmarque '
              '"desligar manutenção ao finalizar a contagem"')
        return redirect(volta)

    valores = {'manutencao_ate': ate_txt if ate else '', 'manutencao_auto': '1' if auto else ''}
    for chave in ('manutencao_titulo', 'manutencao_texto', 'manutencao_titulo_en', 'manutencao_texto_en'):
        texto = (f.get(chave) or '').strip()[:500]
        # em português o campo não fica vazio (volta ao texto padrão); em inglês vazio = usa o português
        valores[chave] = texto or ('' if chave.endswith('_en') else conteudo.PADROES[chave])
    conteudo.salvar(valores)
    db.session.commit()
    era = bool(conteudo.obter('manutencao_ativa'))
    if ativa:
        manutencao.ligar()
    else:
        manutencao.desligar()
    if ativa and not era:
        flash('manutenção ligada: os visitantes já veem a tela "nova coleção". você continua vendo o site normal.')
    elif era and not ativa:
        flash('manutenção desligada — o site voltou ao normal para todos')
    else:
        flash('alterações salvas')
    return redirect(volta)


@bp.route('/manutencao/previa')
@login_required
def manutencao_previa():
    from .manutencao import pagina
    return pagina(manutencao.configurado(), previa=True)


# ── FAQ ──────────────────────────────────────────────────────
FAQ_EXEMPLOS = [
    ('orçamento e agendamento', [
        ('Como faço um orçamento?',
         'É só preencher o formulário de orçamento contando sua ideia, a região do corpo e o tamanho. '
         'Respondemos pelo WhatsApp ou e-mail que você deixar.'),
        ('Preciso pagar um sinal?',
         'Sim. O sinal garante o seu horário e o início da criação da arte, e depois é descontado do valor total.'),
    ]),
    ('cuidados', [
        ('Como me preparar para a sessão?',
         'Durma bem, alimente-se antes, beba bastante água e evite bebida alcoólica no dia anterior.'),
        ('Como cuidar da tatuagem depois?',
         'Você recebe as orientações completas no dia. Em resumo: manter limpa, hidratada e longe do sol e do mar '
         'nas primeiras semanas.'),
    ]),
]


def _texto(campo, limite):
    return (request.form.get(campo) or '').strip()[:limite]


def _reordenar(itens, item, acao):
    """Sobe/desce `item` na lista e renumera a ordem de todos (sem empates)."""
    i = itens.index(item)
    j = i - 1 if acao == 'subir' else i + 1
    if 0 <= j < len(itens):
        itens[i], itens[j] = itens[j], itens[i]
    for n, x in enumerate(itens):
        x.ordem = n


def _secoes():
    return FaqSecao.query.order_by(FaqSecao.ordem, FaqSecao.id).all()


@bp.route('/faq')
@login_required
def faq():
    return render_template('admin/faq.html', secoes=_secoes())


@bp.route('/faq/secao', methods=['POST'])
@login_required
def faq_secao_criar():
    titulo = _texto('titulo', 160)
    if not titulo:
        flash('dê um título para a seção')
    else:
        maior = db.session.query(func.max(FaqSecao.ordem)).scalar()
        s = FaqSecao(titulo=titulo, titulo_en=_texto('titulo_en', 160) or None,
                     ordem=(maior if maior is not None else -1) + 1)
        db.session.add(s)
        db.session.commit()
        flash('seção criada')
        return redirect(url_for('admin.faq') + f'#secao-{s.id}')
    return redirect(url_for('admin.faq'))


@bp.route('/faq/secao/<int:id>', methods=['POST'])
@login_required
def faq_secao(id):
    s = db.session.get(FaqSecao, id) or abort(404)
    acao = request.form.get('acao')
    if acao == 'excluir':
        db.session.delete(s)
        db.session.commit()
        flash('seção excluída')
        return redirect(url_for('admin.faq'))
    if acao in ('subir', 'descer'):
        _reordenar(_secoes(), s, acao)
    else:
        titulo = _texto('titulo', 160)
        if not titulo:
            flash('o título da seção não pode ficar vazio')
            return redirect(url_for('admin.faq') + f'#secao-{id}')
        s.titulo, s.titulo_en = titulo, _texto('titulo_en', 160) or None
        flash('seção salva')
    db.session.commit()
    return redirect(url_for('admin.faq') + f'#secao-{id}')


@bp.route('/faq/pergunta', methods=['POST'])
@login_required
def faq_pergunta_criar():
    s = db.session.get(FaqSecao, request.form.get('secao_id', type=int) or 0) or abort(404)
    pergunta, resposta = _texto('pergunta', 300), _texto('resposta', 5000)
    if not pergunta or not resposta:
        flash('preencha a pergunta e a resposta')
        return redirect(url_for('admin.faq') + f'#secao-{s.id}')
    p = FaqPergunta(secao=s, pergunta=pergunta, resposta=resposta,
                    pergunta_en=_texto('pergunta_en', 300) or None,
                    resposta_en=_texto('resposta_en', 5000) or None,
                    ordem=len(s.perguntas))
    db.session.add(p)
    db.session.commit()
    flash('pergunta adicionada')
    return redirect(url_for('admin.faq') + f'#pergunta-{p.id}')


@bp.route('/faq/pergunta/<int:id>', methods=['POST'])
@login_required
def faq_pergunta(id):
    p = db.session.get(FaqPergunta, id) or abort(404)
    acao = request.form.get('acao')
    if acao == 'excluir':
        secao_id = p.secao_id
        db.session.delete(p)
        db.session.commit()
        flash('pergunta excluída')
        return redirect(url_for('admin.faq') + f'#secao-{secao_id}')
    if acao in ('subir', 'descer'):
        _reordenar(list(p.secao.perguntas), p, acao)
    else:
        pergunta, resposta = _texto('pergunta', 300), _texto('resposta', 5000)
        if not pergunta or not resposta:
            flash('a pergunta e a resposta não podem ficar vazias')
            return redirect(url_for('admin.faq') + f'#pergunta-{id}')
        p.pergunta, p.resposta = pergunta, resposta
        p.pergunta_en = _texto('pergunta_en', 300) or None
        p.resposta_en = _texto('resposta_en', 5000) or None
        nova_secao = db.session.get(FaqSecao, request.form.get('secao_id', type=int) or 0)
        if nova_secao and nova_secao.id != p.secao_id:
            p.secao, p.ordem = nova_secao, len(nova_secao.perguntas)
        flash('pergunta salva')
    db.session.commit()
    return redirect(url_for('admin.faq') + f'#pergunta-{id}')


@bp.route('/faq/exemplos', methods=['POST'])
@login_required
def faq_exemplos():
    """Cria algumas perguntas de exemplo para o estúdio editar (só com o FAQ vazio)."""
    if FaqSecao.query.count():
        flash('o FAQ já tem conteúdo')
    else:
        for i, (titulo, perguntas) in enumerate(FAQ_EXEMPLOS):
            s = FaqSecao(titulo=titulo, ordem=i)
            db.session.add(s)
            for j, (perg, resp) in enumerate(perguntas):
                db.session.add(FaqPergunta(secao=s, pergunta=perg, resposta=resp, ordem=j))
        db.session.commit()
        flash('perguntas de exemplo criadas — revise e edite antes de divulgar')
    return redirect(url_for('admin.faq'))


@bp.route('/senha', methods=['POST'])
@login_required
def senha():
    atual, nova, conf = (request.form.get(k) or '' for k in ('atual', 'nova', 'confirmar'))
    if not current_user.check_password(atual):
        flash('senha atual incorreta')
    elif len(nova) < MIN_SENHA:
        flash(f'a nova senha precisa ter ao menos {MIN_SENHA} caracteres')
    elif nova != conf:
        flash('a confirmação não confere com a nova senha')
    else:
        current_user.set_password(nova)
        db.session.commit()
        session.pop('senha_fraca', None)
        current_app.logger.info('senha alterada por %s', current_user.username)
        flash('senha alterada')
    return redirect(url_for('admin.estudio') + '#senha')
