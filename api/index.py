"""Ponto de entrada na Vercel: todas as rotas caem aqui (veja vercel.json)."""
import os
import sys

# a função roda a partir de api/: garante que o pacote "dan" (na raiz) seja encontrado
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dan import create_app  # noqa: E402

app = create_app()
