"""Ponto de entrada na Vercel: todas as rotas caem aqui (veja vercel.json).

O vercel.json reescreve qualquer endereço para /api/index?__caminho=<endereço original>.
Sem isso, o Flask receberia sempre "/api/index" e responderia 404 para tudo.
dan.vercel.CaminhoOriginal (instalado em create_app) devolve ao Flask o caminho original.
"""
import os
import sys

# a função roda a partir de api/: garante que o pacote "dan" (na raiz) seja encontrado
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dan import create_app  # noqa: E402

app = create_app()  # na Vercel, create_app já instala dan.vercel.CaminhoOriginal
