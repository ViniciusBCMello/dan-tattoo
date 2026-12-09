"""Dados fixos da página de inspirações (imagens em static/img/inspiracoes)."""

FOTOS = {
    'foto01.jpg': ('Sol Radiante',     'Blackwork'),
    'foto02.jpg': ('Adaga & Mariposa', 'Fine line'),
    'foto03.jpg': ('Raízes',           'Ilustrativo'),
    'foto04.jpg': ('Figura Sombria',   'Surrealista'),
    'foto05.jpg': ('Flor & Silhueta',  'Fine line'),
    'foto06.jpg': ('Sol no Braço',     'Blackwork'),
    'foto07.jpg': ('Flor & Estrela',   'Fine line'),
    'foto08.jpg': ('Retrato Lunar',    'Ornamental'),
    'foto09.jpg': ('Andorinhas',       'Fine line'),
}

ZONAS = {
    'cabeca':    ['foto08.jpg', 'foto01.jpg', 'foto03.jpg'],
    'pescoco':   ['foto09.jpg', 'foto07.jpg', 'foto02.jpg'],
    'peito':     ['foto04.jpg', 'foto01.jpg', 'foto05.jpg'],
    'costas':    ['foto03.jpg', 'foto09.jpg', 'foto08.jpg'],
    'abdomen':   ['foto04.jpg', 'foto05.jpg', 'foto03.jpg'],
    'braco':     ['foto06.jpg', 'foto02.jpg', 'foto07.jpg'],
    'antebraco': ['foto02.jpg', 'foto05.jpg', 'foto07.jpg'],
    'mao':       ['foto08.jpg', 'foto09.jpg', 'foto01.jpg'],
    'coxa':      ['foto06.jpg', 'foto04.jpg', 'foto05.jpg'],
    'perna':     ['foto02.jpg', 'foto07.jpg', 'foto04.jpg'],
}


def itens_por_zona():
    return {
        zona: [{'imagem': f'img/inspiracoes/{f}', 'nome': FOTOS[f][0], 'estilo': FOTOS[f][1]}
               for f in fotos]
        for zona, fotos in ZONAS.items()
    }
