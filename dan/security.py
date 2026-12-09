"""Segurança transversal: CSRF, cabeçalhos HTTP (CSP etc.), limites anti-abuso e proxy."""
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from flask import abort, current_app, g, request, session
from werkzeug.middleware.proxy_fix import ProxyFix


# ── CSRF ─────────────────────────────────────────────────────
def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_urlsafe(32)
    return session['_csrf']


def checar_csrf():
    """Chamar em before_request dos blueprints que alteram dados com sessão (admin)."""
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        enviado = request.form.get('_csrf') or request.headers.get('X-CSRF', '')
        esperado = session.get('_csrf', '')
        if not esperado or not hmac.compare_digest(enviado, esperado):
            abort(400, 'sessão expirada — recarregue a página e tente de novo')


# ── redirecionamento seguro ──────────────────────────────────
def destino_seguro(alvo):
    """Só aceita redirecionar para um caminho dentro do próprio site (evita open redirect)."""
    if not alvo or '\\' in alvo or any(ord(c) < 32 for c in alvo):
        return None              # navegadores tratam "\" como "/" → "/\evil.com" vira "//evil.com"
    partes = urlsplit(alvo)
    if partes.scheme or partes.netloc or not alvo.startswith('/') or alvo.startswith('//'):
        return None
    return alvo


# ── cabeçalhos de segurança ──────────────────────────────────
def csp_nonce():
    if not hasattr(g, 'csp_nonce'):
        g.csp_nonce = secrets.token_urlsafe(16)
    return g.csp_nonce


def aplicar_cabecalhos(resp):
    cfg = current_app.config
    imagens = "img-src 'self' data: blob:"
    if cfg.get('ARMAZENAMENTO') == 'supabase' and cfg.get('SUPABASE_URL'):
        imagens += ' ' + cfg['SUPABASE_URL']          # fotos servidas pela CDN do Supabase
    politica = '; '.join([
        "default-src 'self'",
        f"script-src 'self' 'nonce-{csp_nonce()}'",
        # estilos inline são usados no layout; scripts inline NÃO (só com nonce)
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        imagens,
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])
    h = resp.headers
    h.setdefault('Content-Security-Policy', politica)
    h.setdefault('X-Content-Type-Options', 'nosniff')
    h.setdefault('X-Frame-Options', 'DENY')
    h.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    h.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')
    h.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
    if current_app.config.get('HSTS'):
        h.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
    # páginas do admin e respostas com sessão não devem ficar em cache compartilhado
    if request.blueprint == 'admin':
        h['Cache-Control'] = 'no-store'
        h.setdefault('X-Robots-Tag', 'noindex, nofollow')
    elif (request.endpoint == 'static' and not current_app.debug and resp.status_code == 200
          and not request.query_string):
        # CSS/JS/imagens fixas: a CDN guarda por 7 dias (a Vercel limpa a cada deploy).
        # Só sem parâmetros na URL: assim ninguém cria cópias em cache por variações do endereço.
        h['Cache-Control'] = 'public, max-age=3600, s-maxage=604800'
    return resp


# ── limite de tentativas (guardado no banco) ─────────────────
class Limitador:
    """Janela deslizante por chave (ex.: "login:<ip>").

    Fica no banco, e não na memória, porque na Vercel cada requisição pode cair numa
    instância diferente — um contador em memória nunca chegaria ao limite.
    """

    GUARDAR_POR = timedelta(days=1)

    def excedido(self, chave, maximo, janela):
        from .models import Tentativa, agora_utc
        desde = agora_utc() - timedelta(seconds=janela)
        return Tentativa.query.filter(Tentativa.chave == chave[:120],
                                      Tentativa.quando >= desde).count() >= maximo

    def registrar(self, chave, janela=None):
        from .extensions import db
        from .models import Tentativa, agora_utc
        db.session.add(Tentativa(chave=chave[:120], quando=agora_utc()))
        db.session.commit()

    def zerar(self, chave):
        from .extensions import db
        from .models import Tentativa
        Tentativa.query.filter_by(chave=chave[:120]).delete()
        db.session.commit()

    def limpar_antigas(self):
        """Apaga registros com mais de 1 dia (chamado pela tarefa diária). Retorna quantos."""
        from .extensions import db
        from .models import Tentativa, agora_utc
        n = Tentativa.query.filter(Tentativa.quando < agora_utc() - self.GUARDAR_POR).delete()
        db.session.commit()
        return n


limitador = Limitador()


def ip_cliente():
    return request.remote_addr or '?'


# ── inicialização ────────────────────────────────────────────
def init_app(app):
    n = app.config.get('PROXIES_CONFIAVEIS', 0)
    if n:
        # confia em X-Forwarded-For/Proto apenas dos N proxies na frente do app
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)
    app.jinja_env.globals.update(csrf_token=csrf_token, csp_nonce=csp_nonce)
    app.after_request(aplicar_cabecalhos)
