"""Idiomas do site público (português / inglês).

Padrão gettext: o texto em português é a própria chave. Nos templates: {{ _('galeria') }}.
O que não tiver tradução aparece em português. O admin continua só em português.

Escolha do idioma: cookie "lang" (seletor de bandeiras) → senão, idioma do navegador → senão, pt.
"""
from flask import Blueprint, current_app, g, has_request_context, redirect, request, url_for

PADRAO = 'pt'
IDIOMAS = {
    'pt': {'nome': 'Português', 'html': 'pt-BR', 'bandeira': 'img/bandeiras/br.svg'},
    'en': {'nome': 'English', 'html': 'en', 'bandeira': 'img/bandeiras/us.svg'},
}
COOKIE = 'lang'

EN = {
    # navegação / títulos
    'início': 'home',
    'galeria': 'gallery',
    'inspirações': 'inspiration',
    'orçamento': 'quote',
    'pedido recebido': 'request received',
    'idioma': 'language',

    # início
    'solicitar orçamento': 'request a quote',
    'ver galeria': 'see gallery',

    # galeria
    'portfólio': 'portfolio',
    'trabalhos': 'works',
    'todas': 'all',
    'nenhum trabalho ainda': 'no work yet',

    # inspirações
    'referências': 'references',
    'onde será': 'where will',
    'sua tatuagem?': 'your tattoo go?',
    'toque numa região': 'tap a body area',
    'ver costas': 'show back',
    'ver frente': 'show front',
    'Selecione uma região': 'Select an area',
    'para ver sugestões.': 'to see suggestions.',
    'crânio · nuca · têmpora': 'skull · nape · temple',
    'frente · lateral · nuca': 'front · side · nape',
    'centro · clavícula · costela': 'center · collarbone · ribs',
    'coluna · omoplata · cintura': 'spine · shoulder blade · waist',
    'costela · umbigo · quadril': 'ribs · navel · hip',
    'bíceps · ombro · manga': 'biceps · shoulder · sleeve',
    'interno · externo': 'inner · outer',
    'costas · dedos · pulso': 'back of hand · fingers · wrist',
    'lateral · interna · frontal': 'side · inner · front',
    'panturrilha · shin': 'calf · shin',
    'Sol Radiante': 'Radiant Sun',
    'Adaga & Mariposa': 'Dagger & Moth',
    'Raízes': 'Roots',
    'Figura Sombria': 'Shadow Figure',
    'Flor & Silhueta': 'Flower & Silhouette',
    'Sol no Braço': 'Sun on the Arm',
    'Flor & Estrela': 'Flower & Star',
    'Retrato Lunar': 'Lunar Portrait',
    'Andorinhas': 'Swallows',

    # opções do formulário (o valor gravado continua em português)
    'Cabeça': 'Head', 'Pescoço': 'Neck', 'Peito': 'Chest', 'Costas': 'Back',
    'Abdômen': 'Abdomen', 'Braço': 'Arm', 'Antebraço': 'Forearm', 'Mão': 'Hand',
    'Coxa': 'Thigh', 'Canela': 'Shin', 'Outra': 'Other',
    'Fine line': 'Fine line', 'Blackwork': 'Blackwork', 'Ilustrativo': 'Illustrative',
    'Ornamental': 'Ornamental', 'Surrealista': 'Surrealist',
    'Não sei — quero sugestão': "Not sure — I'd like a suggestion",
    'Pequeno (até 5 cm)': 'Small (up to 5 cm)', 'Médio (5–15 cm)': 'Medium (5–15 cm)',
    'Grande (15–30 cm)': 'Large (15–30 cm)', 'Fechamento / manga': 'Full piece / sleeve',

    # formulário de orçamento
    'conte sua ideia': 'tell us your idea',
    'confira os campos destacados abaixo.': 'please check the highlighted fields below.',
    'nome': 'name',
    'whatsapp': 'whatsapp',
    '(21) 99999-9999': '+55 21 99999-9999',
    'região do corpo': 'body area',
    'estilo': 'style',
    'tamanho': 'size',
    'selecione': 'select',
    'descrição': 'description',
    'conte sua ideia, significado, referências...': 'describe your idea, its meaning, references...',
    'imagem de referência (opcional)': 'reference image (optional)',
    'escolher imagem': 'choose image',
    'remover': 'remove',
    'JPG, PNG ou WEBP · até 10 MB': 'JPG, PNG or WEBP · up to 10 MB',
    'enviar pedido': 'send request',
    'enviando…': 'sending…',
    'Obrigado! Seu pedido foi salvo. Para agilizar, envie o resumo pelo WhatsApp do estúdio. A mensagem já vai pronta.':
        'Thank you! Your request was saved. To speed things up, send the summary to the '
        "studio's WhatsApp. The message is already written for you.",
    'Obrigado, %(nome)s! Seu pedido foi salvo. Para agilizar, envie o resumo pelo WhatsApp do estúdio. A mensagem já vai pronta.':
        'Thank you, %(nome)s! Your request was saved. To speed things up, send the summary to the '
        "studio's WhatsApp. The message is already written for you.",
    'enviar pelo whatsapp': 'send via whatsapp',
    'voltar ao início': 'back to home',
    'não foi possível enviar agora. tente novamente.': "couldn't send right now. please try again.",
    'sem conexão. verifique a internet e tente novamente.': 'no connection. check your internet and try again.',

    # validação (servidor e navegador)
    'informe seu nome': 'please enter your name',
    'nome muito longo': 'name is too long',
    'informe um WhatsApp válido, com DDD': 'please enter a valid WhatsApp number, with country code',
    'número muito longo': 'number is too long',
    'selecione a região do corpo': 'please select the body area',
    'selecione o estilo': 'please select the style',
    'selecione o tamanho': 'please select the size',
    'conte um pouco mais sobre a ideia (mín. 10 caracteres)': 'tell us a bit more about your idea (min. 10 characters)',
    'descrição muito longa (máx. 2000 caracteres)': 'description is too long (max. 2000 characters)',
    'envie uma imagem JPG, PNG ou WEBP': 'please upload a JPG, PNG or WEBP image',
    'a imagem é muito grande (máx. 10 MB)': 'the image is too large (max. 10 MB)',
    'a imagem tem resolução grande demais': 'the image resolution is too high',
    'não foi possível ler a imagem enviada': "couldn't read the uploaded image",
    'não foi possível guardar a imagem agora. tente de novo em instantes.':
        "couldn't store the image right now. please try again in a moment.",
    'muitos pedidos em pouco tempo. tente de novo em alguns minutos.':
        'too many requests in a short time. please try again in a few minutes.',

    # páginas de erro
    'erro': 'error',
    'requisição inválida': 'invalid request',
    'acesso negado': 'access denied',
    'página não encontrada': 'page not found',
    'método não permitido': 'method not allowed',
    'arquivo grande demais': 'file too large',
    'muitas tentativas — aguarde alguns minutos': 'too many attempts — please wait a few minutes',
    'algo deu errado do nosso lado': 'something went wrong on our side',

    # orçamento: como funciona e contato
    'como é feito o orçamento': 'how the quote works',
    'como podemos te responder? preencha pelo menos um.': 'how can we get back to you? fill in at least one.',
    'e-mail': 'email',
    'voce@email.com': 'you@email.com',
    'deixe pelo menos um contato: WhatsApp ou e-mail': 'please leave at least one contact: WhatsApp or email',
    'informe um e-mail válido': 'please enter a valid email address',

    # FAQ
    'dúvidas': 'FAQ',
    'perguntas frequentes': 'frequently asked questions',
    'não encontrou sua dúvida?': "didn't find your question?",
    'conte sua ideia no formulário de orçamento e a gente responde.': 'tell us your idea in the quote form and we will get back to you.',

    # manutenção ("nova coleção")
    'em breve': 'coming soon',
    'dias': 'days',
    'horas': 'hours',
    'min': 'min',
    'seg': 'sec',
    'é questão de instantes': 'any moment now',
    'Os últimos detalhes estão sendo finalizados.': 'The final details are being wrapped up.',
    'no instagram': 'on instagram',
    'janeiro': 'January', 'fevereiro': 'February', 'março': 'March', 'abril': 'April',
    'maio': 'May', 'junho': 'June', 'julho': 'July', 'agosto': 'August',
    'setembro': 'September', 'outubro': 'October', 'novembro': 'November', 'dezembro': 'December',
}

TRADUCOES = {'en': EN}


def idioma_atual():
    if has_request_context():
        return getattr(g, 'idioma', PADRAO)
    return PADRAO


def traduzir(texto, **valores):
    traducao = TRADUCOES.get(idioma_atual(), {}).get(texto, texto)
    return traducao % valores if valores else traducao


_ = traduzir


def _detectar():
    escolhido = request.cookies.get(COOKIE)
    if escolhido in IDIOMAS:
        return escolhido
    return request.accept_languages.best_match(list(IDIOMAS), default=PADRAO)


bp = Blueprint('idioma', __name__)


@bp.route('/idioma/<codigo>')
def trocar(codigo):
    from .security import destino_seguro
    if codigo not in IDIOMAS:
        codigo = PADRAO
    destino = destino_seguro(request.args.get('next')) or url_for('publico.index')
    resp = redirect(destino)
    resp.set_cookie(COOKIE, codigo, max_age=365 * 24 * 3600, samesite='Lax',
                    secure=current_app.config.get('SESSION_COOKIE_SECURE', False))
    return resp


def init_app(app):
    @app.before_request
    def _definir_idioma():
        # o painel admin é sempre em português
        g.idioma = PADRAO if request.blueprint == 'admin' else _detectar()

    @app.after_request
    def _vary(resp):
        # a mesma URL muda conforme o idioma: caches não podem misturar as versões
        resp.vary.add('Cookie')
        resp.vary.add('Accept-Language')
        return resp

    app.jinja_env.globals.update(_=traduzir, idioma_atual=idioma_atual, IDIOMAS=IDIOMAS)
    app.register_blueprint(bp)
