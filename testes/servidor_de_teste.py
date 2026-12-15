"""Sobe o host real com a injecao de entrada GRAVADA em arquivo, e nao executada,
para testar pelo navegador sem mexer no PC de quem esta usando.

Uso: MEUDESK_DADOS=<pasta temporaria> python -m testes.servidor_de_teste <porta> <registro.jsonl>
NAO prova: que o Windows aceita a injecao (isso e testes/teste_injecao.py).
"""
import asyncio
import json
import logging
import os
import sys

assert os.environ.get("MEUDESK_DADOS"), "defina MEUDESK_DADOS para nao tocar na senha real"

from meudesk import __main__ as principal, entrada, tela  # noqa: E402
from meudesk.auth import Cofre  # noqa: E402
from meudesk.config import carregar  # noqa: E402

registro = open(sys.argv[2], "w", encoding="utf-8", buffering=1)


def gravar(*evs):
    for e in evs:
        if e.tipo == 0:
            m = e.u.mi
            registro.write(json.dumps({"mouse": [m.dx, m.dy, m.dados, m.flags]}) + "\n")
        else:
            k = e.u.ki
            registro.write(json.dumps({"tecla": [k.scan, k.flags]}) + "\n")


entrada._enviar = gravar
tela.gravar_clip = lambda t: registro.write(json.dumps({"clip": t}) + "\n")
logging.basicConfig(level=logging.INFO)
cfg = carregar()
cfg["servidor"]["porta"] = int(sys.argv[1])
cofre = Cofre(1)
cofre.definir_senha("senha-de-teste")
tela.ativar_dpi()
principal.ctypes.windll.winmm.timeBeginPeriod(1)
asyncio.run(principal._servir(cfg, cofre))
