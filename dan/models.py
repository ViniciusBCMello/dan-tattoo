"""Modelos do banco de dados."""
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def agora_utc():
    """UTC sem fuso (naive), compatível com as datas já gravadas no banco."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def para_local(dt_utc, fuso):
    """Data UTC (naive, como vem do banco) → horário local do estúdio."""
    from zoneinfo import ZoneInfo
    return dt_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(fuso))


def inicio_do_dia_utc(fuso):
    """Meia-noite de hoje no fuso do estúdio, convertida para UTC naive (para consultas)."""
    from zoneinfo import ZoneInfo
    agora_local = datetime.now(ZoneInfo(fuso))
    meia_noite = agora_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return meia_noite.astimezone(timezone.utc).replace(tzinfo=None)


# ── Administrador ────────────────────────────────────────────
class Admin(UserMixin, db.Model):
    __tablename__ = 'admins'

    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<Admin {self.username}>'


# ── Tatuagem / Galeria ───────────────────────────────────────
class Tattoo(db.Model):
    __tablename__ = 'tattoos'

    id        = db.Column(db.Integer, primary_key=True)
    titulo    = db.Column(db.String(120))
    categoria = db.Column(db.String(60), nullable=False)
    # categorias: editáveis no admin (estúdio → categorias)
    imagem    = db.Column(db.String(256), nullable=False)
    # caminho relativo a UPLOAD_DIR, ex.: "gallery/abc123.jpg" (servido em /media/...)
    destaque  = db.Column(db.Boolean, default=False)   # aparece na capa (início)
    visivel   = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    # visivel=False some da galeria; se também for destaque, continua aparecendo na capa
    ordem     = db.Column(db.Integer, default=0)
    criado_em = db.Column(db.DateTime, default=agora_utc)

    def __repr__(self):
        return f'<Tattoo {self.id} {self.categoria}>'


# ── Orçamento ────────────────────────────────────────────────
class Orcamento(db.Model):
    __tablename__ = 'orcamentos'

    id           = db.Column(db.Integer, primary_key=True)
    nome         = db.Column(db.String(120), nullable=False)
    # contato: o cliente informa ao menos um dos dois
    whatsapp     = db.Column(db.String(30))
    email        = db.Column(db.String(254))
    regiao       = db.Column(db.String(60))
    estilo       = db.Column(db.String(60))
    tamanho      = db.Column(db.String(30))
    descricao    = db.Column(db.Text)
    referencia   = db.Column(db.String(256))   # caminho da imagem enviada
    status       = db.Column(db.String(30), default='novo')
    # status: novo | analise | aprovado | recusado
    nota_interna = db.Column(db.Text)
    idioma       = db.Column(db.String(5), nullable=False, default='pt', server_default='pt')
    # idioma em que o cliente preencheu o site (pt | en) — para responder no mesmo idioma
    criado_em    = db.Column(db.DateTime, default=agora_utc)

    agendamentos = db.relationship('Agenda', backref='orcamento', lazy=True)
    respostas = db.relationship('Resposta', backref='orcamento', lazy=True,
                                cascade='all, delete-orphan', order_by='Resposta.criado_em')

    def __repr__(self):
        return f'<Orcamento {self.id} {self.nome} [{self.status}]>'


# ── Respostas do estúdio ao cliente ──────────────────────────
class Resposta(db.Model):
    __tablename__ = 'respostas'

    id           = db.Column(db.Integer, primary_key=True)
    orcamento_id = db.Column(db.Integer, db.ForeignKey('orcamentos.id', ondelete='CASCADE'),
                             nullable=False, index=True)
    canal        = db.Column(db.String(20), nullable=False)    # email | whatsapp
    texto        = db.Column(db.Text, nullable=False)
    enviado      = db.Column(db.Boolean, nullable=False, default=False)
    # email: True quando o servidor de e-mail aceitou; whatsapp: o admin abriu a conversa
    erro         = db.Column(db.String(300))
    criado_em    = db.Column(db.DateTime, default=agora_utc)


# ── FAQ (perguntas frequentes) ───────────────────────────────
class FaqSecao(db.Model):
    __tablename__ = 'faq_secoes'

    id        = db.Column(db.Integer, primary_key=True)
    titulo    = db.Column(db.String(160), nullable=False)
    titulo_en = db.Column(db.String(160))
    ordem     = db.Column(db.Integer, nullable=False, default=0)

    perguntas = db.relationship('FaqPergunta', backref='secao', lazy=True,
                                cascade='all, delete-orphan', order_by='FaqPergunta.ordem')


class FaqPergunta(db.Model):
    __tablename__ = 'faq_perguntas'

    id          = db.Column(db.Integer, primary_key=True)
    secao_id    = db.Column(db.Integer, db.ForeignKey('faq_secoes.id', ondelete='CASCADE'),
                            nullable=False, index=True)
    pergunta    = db.Column(db.String(300), nullable=False)
    resposta    = db.Column(db.Text, nullable=False)
    pergunta_en = db.Column(db.String(300))
    resposta_en = db.Column(db.Text)
    ordem       = db.Column(db.Integer, nullable=False, default=0)


# ── Agenda (fase 3.4 — estrutura; ativada na fase 5) ─────────
class Agenda(db.Model):
    __tablename__ = 'agenda'

    id           = db.Column(db.Integer, primary_key=True)
    data         = db.Column(db.Date, nullable=False)
    horario      = db.Column(db.Time, nullable=False)
    orcamento_id = db.Column(db.Integer, db.ForeignKey('orcamentos.id'))
    status       = db.Column(db.String(20), default='pendente')
    # status: pendente | confirmado | cancelado
    criado_em    = db.Column(db.DateTime, default=agora_utc)

    def __repr__(self):
        return f'<Agenda {self.data} {self.horario} [{self.status}]>'


# ── Limite de tentativas (login, pedidos) ────────────────────
class Tentativa(db.Model):
    __tablename__ = 'tentativas'

    id     = db.Column(db.Integer, primary_key=True)
    chave  = db.Column(db.String(120), nullable=False, index=True)   # ex.: "login:203.0.113.9"
    quando = db.Column(db.DateTime, nullable=False, index=True)


# ── Configurações do site ────────────────────────────────────
class SiteConfig(db.Model):
    __tablename__ = 'site_config'

    chave = db.Column(db.String(80), primary_key=True)
    valor = db.Column(db.Text)

    def __repr__(self):
        return f'<Config {self.chave}>'
