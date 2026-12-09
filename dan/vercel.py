"""Ajustes para rodar na Vercel."""
from urllib.parse import parse_qsl, urlencode

PARAMETRO = '__caminho'


class CaminhoOriginal:
    """Middleware WSGI: troca PATH_INFO pelo caminho original enviado pelo rewrite."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        pares = parse_qsl(environ.get('QUERY_STRING', ''), keep_blank_values=True)
        caminhos = [v for k, v in pares if k == PARAMETRO]
        if caminhos:
            caminho = '/' + caminhos[-1].lstrip('/')
            # WSGI: PATH_INFO é o caminho em bytes UTF-8 lidos como latin-1
            environ['PATH_INFO'] = caminho.encode('utf-8').decode('latin-1')
            environ['SCRIPT_NAME'] = ''
            environ['QUERY_STRING'] = urlencode([(k, v) for k, v in pares if k != PARAMETRO])
        return self.wsgi_app(environ, start_response)
