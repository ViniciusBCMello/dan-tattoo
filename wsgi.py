"""Ponto de entrada para o servidor de produção: gunicorn wsgi:app"""
from dan import create_app

app = create_app()
