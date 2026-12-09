"""Configuração do gunicorn (produção, Linux): gunicorn wsgi:app"""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get('WEB_CONCURRENCY', '2'))
threads = 2
timeout = 60                 # uploads de fotos podem demorar em conexões lentas
accesslog = '-'
errorlog = '-'
forwarded_allow_ips = '*'    # o ProxyFix do app decide em quem confiar (PROXIES_CONFIAVEIS)
