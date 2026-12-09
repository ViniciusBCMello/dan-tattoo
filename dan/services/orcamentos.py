"""Orçamento: opções do formulário, validação e link de WhatsApp com o resumo."""
import re
from urllib.parse import quote

from ..i18n import _
from .email import email_valido

# ── opções do formulário ─────────────────────────────────────
# os valores de região/estilo batem com os links "quero esta" da página inspirações
REGIOES = ['Cabeça', 'Pescoço', 'Peito', 'Costas', 'Abdômen', 'Braço',
           'Antebraço', 'Mão', 'Coxa', 'Canela', 'Outra']

ESTILOS = ['Fine line', 'Blackwork', 'Ilustrativo', 'Ornamental',
           'Surrealista', 'Não sei — quero sugestão']

TAMANHOS = ['Pequeno (até 5 cm)', 'Médio (5–15 cm)',
            'Grande (15–30 cm)', 'Fechamento / manga']

MAX_LADO_REFERENCIA = 1600   # px — maior lado da imagem de referência


def casar_opcao(valor, opcoes):
    """Devolve a opção que corresponde a `valor` (sem diferenciar maiúsculas), ou ''."""
    if not valor:
        return ''
    v = valor.strip().lower()
    for o in opcoes:
        if o.lower() == v:
            return o
    return ''


def so_digitos(texto):
    return re.sub(r'\D', '', texto or '')


def numero_internacional(texto, pais_padrao='55'):
    """Número no formato do wa.me (só dígitos, com código do país).

    Brasileiros costumam digitar só DDD + número, ex.: "(21) 99999-9999" (10 ou 11 dígitos).
    Nesse caso o código do Brasil (55) é acrescentado. Números escritos com "+" ficam como estão.
    """
    digitos = so_digitos(texto)
    if (texto or '').strip().startswith('+') or len(digitos) not in (10, 11):
        return digitos
    return pais_padrao + digitos


# ── validação ────────────────────────────────────────────────
def validar(form):
    """Valida o formulário. Retorna (dados_limpos, erros) — erros é {campo: mensagem}."""
    dados = {
        'nome':      (form.get('nome') or '').strip(),
        'whatsapp':  (form.get('whatsapp') or '').strip(),
        'email':     (form.get('email') or '').strip().lower(),
        'regiao':    casar_opcao(form.get('regiao'), REGIOES),
        'estilo':    casar_opcao(form.get('estilo'), ESTILOS),
        'tamanho':   casar_opcao(form.get('tamanho'), TAMANHOS),
        'descricao': (form.get('descricao') or '').strip(),
    }
    erros = {}

    if len(dados['nome']) < 2:
        erros['nome'] = _('informe seu nome')
    elif len(dados['nome']) > 120:
        erros['nome'] = _('nome muito longo')

    # contato: WhatsApp e/ou e-mail — pelo menos um
    if not dados['whatsapp'] and not dados['email']:
        erros['contato'] = _('deixe pelo menos um contato: WhatsApp ou e-mail')
    if dados['whatsapp']:
        digitos = so_digitos(dados['whatsapp'])
        if not 8 <= len(digitos) <= 15:
            erros['whatsapp'] = _('informe um WhatsApp válido, com DDD')
        elif len(dados['whatsapp']) > 30:
            erros['whatsapp'] = _('número muito longo')
    if dados['email'] and not email_valido(dados['email']):
        erros['email'] = _('informe um e-mail válido')
    dados['whatsapp'] = dados['whatsapp'] or None
    dados['email'] = dados['email'] or None

    if not dados['regiao']:
        erros['regiao'] = _('selecione a região do corpo')
    if not dados['estilo']:
        erros['estilo'] = _('selecione o estilo')
    if not dados['tamanho']:
        erros['tamanho'] = _('selecione o tamanho')

    if len(dados['descricao']) < 10:
        erros['descricao'] = _('conte um pouco mais sobre a ideia (mín. 10 caracteres)')
    elif len(dados['descricao']) > 2000:
        erros['descricao'] = _('descrição muito longa (máx. 2000 caracteres)')

    return dados, erros


# ── WhatsApp ─────────────────────────────────────────────────
RESUMO = {
    # a mensagem é enviada PELO cliente, então vai no idioma dele
    'pt': {'ola': 'Olá! Acabei de pedir um orçamento pelo site (pedido #{id}).',
           'nome': 'Nome', 'regiao': 'Região', 'estilo': 'Estilo', 'tamanho': 'Tamanho',
           'ideia': 'Ideia', 'ref': 'Enviei uma imagem de referência junto com o pedido.'},
    'en': {'ola': 'Hi! I just requested a quote on your website (request #{id}).',
           'nome': 'Name', 'regiao': 'Body area', 'estilo': 'Style', 'tamanho': 'Size',
           'ideia': 'Idea', 'ref': 'I also sent a reference image with the request.'},
}


def link_whatsapp(numero_estudio, orc):
    """Link wa.me para o cliente enviar ao estúdio o resumo do pedido."""
    from ..i18n import TRADUCOES
    idioma = orc.idioma if orc.idioma in RESUMO else 'pt'
    r, tr = RESUMO[idioma], TRADUCOES.get(idioma, {})
    linhas = [
        r['ola'].format(id=orc.id),
        '',
        f"*{r['nome']}:* {orc.nome}",
        *([f'*WhatsApp:* {orc.whatsapp}'] if orc.whatsapp else []),
        *([f'*E-mail:* {orc.email}'] if orc.email else []),
        f"*{r['regiao']}:* {tr.get(orc.regiao, orc.regiao)}",
        f"*{r['estilo']}:* {tr.get(orc.estilo, orc.estilo)}",
        f"*{r['tamanho']}:* {tr.get(orc.tamanho, orc.tamanho)}",
        '',
        f"*{r['ideia']}:*",
        orc.descricao,
    ]
    if orc.referencia:
        linhas += ['', r['ref']]
    texto = '\n'.join(linhas)
    return f'https://wa.me/{numero_internacional(numero_estudio)}?text={quote(texto)}'
