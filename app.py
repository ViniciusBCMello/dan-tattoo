"""Servidor de desenvolvimento: python app.py  (NÃO use em produção — veja DEPLOY.md)."""
from dan import create_app

app = create_app()

if __name__ == '__main__':
    if not app.debug:
        raise SystemExit('app.py é só para desenvolvimento (APP_ENV=desenvolvimento). '
                         'Em produção use: gunicorn wsgi:app')
    app.run(host='127.0.0.1', port=5000, debug=True)
