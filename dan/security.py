"""Segurança transversal: CSRF, cabeçalhos HTTP (CSP etc.), limites anti-abuso e proxy."""
import hmac
import secrets
import threading
import time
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
    politica = '; '.join([
        "default-src 'self'",
        f"script-src 'self' 'nonce-{csp_nonce()}'",
        # estilos inline são usados no layout; scripts inline NÃO (só com nonce)
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob:",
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
    return resp


# ── limite de tentativas (memória do processo) ───────────────
class Limitador:
    """Janela deslizante simples por chave (ex.: IP).

    Fica na memória de cada processo: com N workers do gunicorn o limite efetivo
    é até N× maior. Suficiente para um site pequeno; para mais, troque por Redis.
    """

    def __init__(self):
        self._eventos = {}
        self._trava = threading.Lock()

    def _limpar(self, chave, janela, agora):
        lista = [t for t in self._eventos.get(chave, []) if agora - t < janela]
        if lista:
            self._eventos[chave] = lista
        else:
            self._eventos.pop(chave, None)
        return lista

    def excedido(self, chave, maximo, janela):
        with self._trava:
            return len(self._limpar(chave, janela, time.monotonic())) >= maximo

    def registrar(self, chave, janela):
        with self._trava:
            agora = time.monotonic()
            self._limpar(chave, janela, agora)
            self._eventos.setdefault(chave, []).append(agora)
            if len(self._eventos) > 10_000:          # evita crescer sem limite
                self._eventos.clear()

    def zerar(self, chave):
        with self._trava:
            self._eventos.pop(chave, None)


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
