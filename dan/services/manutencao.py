"""Modo manutenção: o site mostra a tela "nova coleção" para os visitantes.

As opções ficam em SiteConfig (veja conteudo.CAMPOS_MANUTENCAO). A data de volta é gravada
no fuso do estúdio, como o admin digita ("2026-12-13T10:00"); aqui ela vira UTC.
Se "desligar ao finalizar a contagem" estiver marcado, a manutenção se desliga sozinha
na primeira visita depois da hora marcada — não depende do cron.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import current_app

from ..extensions import db
from ..models import agora_utc
from . import conteudo

FORMATO = '%Y-%m-%dT%H:%M'


@dataclass
class Estado:
    ativa: bool
    ate: datetime | None = None      # UTC (naive), ou None sem data
    auto: bool = False

    def segundos_restantes(self, agora=None):
        if not self.ate:
            return None
        return max(0, int((self.ate - (agora or agora_utc())).total_seconds()))


def ler_data_local(texto, fuso):
    """'2026-12-13T10:00' no fuso do estúdio → datetime UTC naive. Vazio ou inválido → None."""
    try:
        local = datetime.strptime((texto or '').strip()[:16], FORMATO)
    except ValueError:
        return None
    return local.replace(tzinfo=ZoneInfo(fuso)).astimezone(timezone.utc).replace(tzinfo=None)


def estado(desligar_se_venceu=True):
    """Situação atual. Desliga (e grava) a manutenção vencida quando o modo automático está ligado."""
    if not conteudo.obter('manutencao_ativa'):
        return Estado(ativa=False)
    ate = ler_data_local(conteudo.obter('manutencao_ate'), current_app.config['FUSO'])
    auto = bool(conteudo.obter('manutencao_auto'))
    if desligar_se_venceu and auto and ate and agora_utc() >= ate:
        desligar()
        current_app.logger.info('manutenção desligada automaticamente (fim da contagem)')
        return Estado(ativa=False)
    return Estado(ativa=True, ate=ate, auto=auto)


def configurado():
    """O que a tela mostraria agora, mesmo com a manutenção desligada (prévia do admin)."""
    return Estado(ativa=True, ate=ler_data_local(conteudo.obter('manutencao_ate'), current_app.config['FUSO']),
                  auto=bool(conteudo.obter('manutencao_auto')))


def ligar():
    if not conteudo.obter('manutencao_ativa'):
        conteudo.salvar({'manutencao_ativa': '1',
                         'manutencao_desde': agora_utc().strftime('%Y-%m-%dT%H:%M:%S')})
        db.session.commit()


def desligar():
    conteudo.salvar({'manutencao_ativa': '', 'manutencao_desde': ''})
    db.session.commit()


def ligada_desde():
    try:
        return datetime.strptime(conteudo.obter('manutencao_desde'), '%Y-%m-%dT%H:%M:%S')
    except ValueError:
        return None
