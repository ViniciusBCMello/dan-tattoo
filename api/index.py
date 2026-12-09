"""Ponto de entrada na Vercel: todas as rotas caem aqui (veja vercel.json).

O vercel.json reescreve qualquer endereço para /api/index?__caminho=<endereço original>.
Sem isso, o Flask receberia sempre "/api/index" e responderia 404 para tudo.
dan.vercel.CaminhoOriginal devolve ao Flask o caminho que o visitante abriu.
"""
import os
import sys

# a função roda a partir de api/: garante que o pacote "dan" (na raiz) seja encontrado
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dan import create_app  # noqa: E402
from dan.vercel import CaminhoOriginal  # noqa: E402

app = create_app()
app.wsgi_app = CaminhoOriginal(app.wsgi_app)
