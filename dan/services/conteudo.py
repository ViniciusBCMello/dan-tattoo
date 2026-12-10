"""Fase 4.5 / 4.6 — textos, imagens e dados do estúdio editáveis pelo admin (tabela site_config).

Os valores padrão são os textos que já estavam no site: nada muda até o admin editar.
"""
from markupsafe import Markup, escape

from ..extensions import db
from ..models import SiteConfig

# texto padrão de "como é feito o orçamento" (editável no admin → textos do site)
PROCESSO_PT = """\
primeiro conversamos sobre a sua ideia, referências e o que você gostaria de transmitir com a tatuagem. \
A partir disso, desenvolvo uma composição exclusiva, pensada especialmente para você e pra região do corpo \
onde pretende tatuar.

O valor depende principalmente do tamanho, da complexidade e do nível de detalhes do projeto. \
Pra gente começar a criação da arte, trabalho com um sinal de agendamento, que depois é descontado \
do valor total da tatuagem.

Se quiser, podemos começar conversando um pouquinho mais sobre a sua ideia pra eu entender melhor \
o que você imagina e conseguir te passar um orçamento"""

PROCESSO_EN = """\
first we talk about your idea, your references and what you would like the tattoo to convey. \
From there, I develop an exclusive composition, designed especially for you and for the area of the body \
where you plan to get tattooed.

The price depends mainly on the size, complexity and level of detail of the project. \
To start creating the artwork, I work with a booking deposit, which is later deducted \
from the total price of the tattoo.

If you like, we can start by talking a little more about your idea, so I can better understand \
what you have in mind and give you a quote."""

# chave: (rótulo no admin, valor padrão, tipo do campo)
CAMPOS_CONTEUDO = {
    'hero_titulo':     ('título do topo',               'Dan',                'text'),
    'hero_subtitulo':  ('subtítulo',                    'tattoo artist',      'text'),
    'hero_local':      ('cidade (topo)',                'Rio de Janeiro',     'text'),
    'hero_status':     ('aviso de agenda',              'Bookings Open',      'text'),
    'frase':           ('frase de destaque',
                        'surrealismo,\n*fine line*,\ndistorção da realidade',  'textarea'),
    'sobre_titulo':    ('título da seção "sobre"',      'sobre o estúdio',    'text'),
    'sobre_texto':     ('bio do artista / estúdio',     '',                   'textarea'),
    'rodape_local':    ('cidade (rodapé)',              'Rio de Janeiro',     'text'),
    'orcamento_processo': ('como é feito o orçamento (página de orçamento)', PROCESSO_PT, 'textarea'),

    # versão em inglês — vazio = mostra o texto em português
    'hero_subtitulo_en': ('subtítulo (inglês)',         'tattoo artist',      'text'),
    'hero_status_en':    ('aviso de agenda (inglês)',   'Bookings Open',      'text'),
    'frase_en':          ('frase de destaque (inglês)',
                          'surrealism,\n*fine line*,\ndistortion of reality', 'textarea'),
    'sobre_titulo_en':   ('título da seção "sobre" (inglês)', 'about the studio', 'text'),
    'sobre_texto_en':    ('bio do artista / estúdio (inglês)', '',            'textarea'),
    'orcamento_processo_en': ('como é feito o orçamento (inglês)', PROCESSO_EN, 'textarea'),
}

CAMPOS_ESTUDIO = {
    'estudio_nome':    ('nome do estúdio',              'dan.',               'text'),
    'whatsapp':        ('WhatsApp do estúdio',          '',                   'tel'),
    'instagram':       ('Instagram',                    '@dan.tattoo',        'text'),
    'endereco':        ('endereço',                     '',                   'textarea'),
    'horarios':        ('horários de atendimento',      '',                   'textarea'),
    'horarios_en':     ('horários de atendimento (inglês)', '',               'textarea'),
    'categorias':      ('categorias da galeria (uma por linha)',
                        'fineline\nblackwork\nilustrativo\nornamental\nsurrealista', 'textarea'),
}

# campos com versão em inglês ("<chave>_en")
TRADUZIVEIS = ('hero_subtitulo', 'hero_status', 'frase', 'sobre_titulo', 'sobre_texto', 'horarios',
               'orcamento_processo', 'manutencao_titulo', 'manutencao_texto')

# avisos por e-mail. O servidor de envio (SMTP) e a senha ficam no .env, nunca aqui.
CAMPOS_EMAIL = {
    'notificar_pedidos': ('avisar por e-mail quando chegar um pedido novo', '1', 'checkbox'),
    'email_notificacao': ('e-mail(s) que recebem o aviso',      '',   'text'),
    'email_contato':     ('e-mail para o cliente responder',    '',   'email'),
}

# modo manutenção (tela "nova coleção"). manutencao_ate = data/hora de volta no fuso do estúdio.
CAMPOS_MANUTENCAO = {
    'manutencao_ativa':     ('site em manutenção',                          '',  'checkbox'),
    'manutencao_ate':       ('data e hora de volta (opcional)',             '',  'datetime-local'),
    'manutencao_auto':      ('desligar manutenção ao finalizar a contagem', '',  'checkbox'),
    'manutencao_titulo':    ('título',     'uma nova\ncoleção\n*está chegando*', 'textarea'),
    'manutencao_texto':     ('texto',      'Estamos selecionando os próximos\ntrabalhos. Volte em alguns dias.',
                             'textarea'),
    'manutencao_titulo_en': ('título (inglês)', 'a new\ncollection\n*is on its way*', 'textarea'),
    'manutencao_texto_en':  ('texto (inglês)',  "We're selecting the next\npieces. Come back in a few days.",
                             'textarea'),
}
# gravado pelo sistema (não aparece no formulário): quando a manutenção foi ligada, em UTC
INTERNOS = {'manutencao_desde': ''}

# imagens editáveis: "img/..." = arquivo fixo em /static; "site/..." = upload em /media; vazio = sem imagem
IMAGENS = {
    'hero_imagem':  ('foto do topo (início)', 'img/hero.jpg'),
    'sobre_imagem': ('foto do artista',       ''),
}

PADROES = {k: v[1] for k, v in {**CAMPOS_CONTEUDO, **CAMPOS_ESTUDIO, **CAMPOS_EMAIL,
                                 **CAMPOS_MANUTENCAO}.items()}
PADROES.update(INTERNOS)
PADROES.update({k: v[1] for k, v in IMAGENS.items()})


def obter_tudo(idioma='pt'):
    """Dicionário com todos os valores: o que está no banco, ou o padrão.

    Com idioma='en', os campos traduzíveis usam a versão "_en" quando ela estiver preenchida.
    """
    valores = dict(PADROES)
    for c in SiteConfig.query.all():
        if c.chave in valores and c.valor is not None:
            valores[c.chave] = c.valor
    if idioma == 'en':
        for chave in TRADUZIVEIS:
            if (valores.get(f'{chave}_en') or '').strip():
                valores[chave] = valores[f'{chave}_en']
    return valores


def obter(chave):
    c = db.session.get(SiteConfig, chave)
    return c.valor if c and c.valor is not None else PADROES.get(chave, '')


def salvar(valores):
    """Grava {chave: valor} (só chaves conhecidas). Não faz commit."""
    for chave, valor in valores.items():
        if chave not in PADROES:
            continue
        c = db.session.get(SiteConfig, chave)
        if c is None:
            db.session.add(SiteConfig(chave=chave, valor=valor))
        else:
            c.valor = valor


def categorias():
    linhas = (obter('categorias') or '').splitlines()
    vistas, saida = set(), []
    for l in linhas:
        l = l.strip()
        if l and l.lower() not in vistas:
            vistas.add(l.lower())
            saida.append(l)
    return saida


def texto_rico(texto):
    """Texto simples → HTML seguro: quebra de linha vira <br>, *trecho* vira destaque."""
    partes = []
    for linha in (texto or '').splitlines():
        segs = escape(linha).split('*')
        html = ''.join(
            str(s) if i % 2 == 0 else f'<em style="color: var(--earth);">{s}</em>'
            for i, s in enumerate(segs)
        )
        partes.append(html)
    return Markup('<br>'.join(partes))
