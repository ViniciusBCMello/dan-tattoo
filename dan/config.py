"""Configuração por ambiente. Escolha com APP_ENV=desenvolvimento|producao|teste (padrão: desenvolvimento)."""
import os

from dotenv import load_dotenv

load_dotenv()

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTANCE = os.path.join(RAIZ, 'instance')
CHAVE_DEV = 'dev-inseguro-nao-use-em-producao'


def _url_banco():
    url = os.environ.get('DATABASE_URL') or f'sqlite:///{os.path.join(INSTANCE, "dan.db")}'
    # Render/Heroku entregam "postgres://"; o SQLAlchemy 2 exige "postgresql+psycopg://"
    if url.startswith('postgres://'):
        url = 'postgresql+psycopg://' + url[len('postgres://'):]
    elif url.startswith('postgresql://'):
        url = 'postgresql+psycopg://' + url[len('postgresql://'):]
    return url


class Base:
    SECRET_KEY = os.environ.get('SECRET_KEY', CHAVE_DEV)

    SQLALCHEMY_DATABASE_URI = _url_banco()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}

    # uploads ficam FORA do código (instance/uploads), para sobreviver a novos deploys.
    # Em produção aponte UPLOAD_DIR para o disco persistente do servidor.
    UPLOAD_DIR = os.environ.get('UPLOAD_DIR') or os.path.join(INSTANCE, 'uploads')
    MAX_CONTENT_LENGTH = 40 * 1024 * 1024        # por envio (vários arquivos na galeria)
    MAX_BYTES_ARQUIVO = 10 * 1024 * 1024         # por imagem
    MAX_PIXELS_IMAGEM = 40_000_000               # proteção contra "bombas" de descompressão
    EXTENSOES_IMAGEM = {'png', 'jpg', 'jpeg', 'webp'}

    # sessão / cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_DURATION = 14 * 24 * 3600

    # atrás de proxy (Render, Railway, Nginx): número de proxies confiáveis
    PROXIES_CONFIAVEIS = int(os.environ.get('PROXIES_CONFIAVEIS', '0'))

    # estúdio (o admin pode sobrescrever em /admin/estudio)
    STUDIO_WHATSAPP = os.environ.get('STUDIO_WHATSAPP', '')
    STUDIO_INSTAGRAM = os.environ.get('STUDIO_INSTAGRAM', '@dan.tattoo')

    # e-mail (aviso de pedido novo e respostas ao cliente). Credenciais só aqui, nunca no banco.
    # Gmail: SMTP_HOST=smtp.gmail.com, porta 587, starttls e uma "senha de app".
    SMTP_HOST = os.environ.get('SMTP_HOST', '')
    SMTP_PORTA = int(os.environ.get('SMTP_PORTA', '587'))
    SMTP_SEGURANCA = os.environ.get('SMTP_SEGURANCA', 'starttls')   # starttls | ssl | nenhuma
    SMTP_USUARIO = os.environ.get('SMTP_USUARIO', '')
    SMTP_SENHA = os.environ.get('SMTP_SENHA', '')
    SMTP_REMETENTE = os.environ.get('SMTP_REMETENTE', '')           # ex.: contato@seudominio.com
    EMAIL_BACKEND = 'smtp'
    EMAIL_ASSINCRONO = True
    # endereço público do site, usado nos links dos e-mails (ex.: https://dan.tattoo)
    SITE_URL = os.environ.get('SITE_URL', '').rstrip('/')

    # fuso do estúdio: o banco guarda UTC; o admin mostra neste fuso
    FUSO = os.environ.get('FUSO', 'America/Sao_Paulo')

    # agendamento — estrutura pronta, ativada na fase 5
    AGENDA_ATIVA = False

    # limites anti-abuso (por IP, por processo)
    LIMITE_LOGIN = (5, 5 * 60)          # 5 falhas → bloqueia 5 min
    LIMITE_ORCAMENTO = (5, 10 * 60)     # 5 pedidos a cada 10 min

    HSTS = False


class Desenvolvimento(Base):
    DEBUG = True


class Producao(Base):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    PREFERRED_URL_SCHEME = 'https'
    HSTS = True

    @classmethod
    def validar(cls):
        erros = []
        chave = cls.SECRET_KEY or ''
        if (not os.environ.get('SECRET_KEY') or chave == CHAVE_DEV
                or len(chave) < 32 or 'troque' in chave.lower()):
            erros.append('defina SECRET_KEY com ao menos 32 caracteres aleatórios')
        if not os.environ.get('DATABASE_URL'):
            erros.append('defina DATABASE_URL (PostgreSQL recomendado em produção)')
        if erros:
            raise RuntimeError('configuração de produção inválida: ' + '; '.join(erros))


class Teste(Base):
    TESTING = True
    SECRET_KEY = 'teste'
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    SQLALCHEMY_ENGINE_OPTIONS = {}
    LIMITE_LOGIN = (5, 5 * 60)
    LIMITE_ORCAMENTO = (1000, 60)
    EMAIL_BACKEND = 'memoria'           # e-mails ficam em app.extensions['emails_enviados']
    EMAIL_ASSINCRONO = False
    SMTP_REMETENTE = 'site@teste.local'


AMBIENTES = {'desenvolvimento': Desenvolvimento, 'producao': Producao, 'teste': Teste}


def obter(nome=None):
    nome = nome or os.environ.get('APP_ENV', 'desenvolvimento')
    if nome not in AMBIENTES:
        raise RuntimeError(f'APP_ENV inválido: {nome!r} (use {", ".join(AMBIENTES)})')
    return AMBIENTES[nome]
