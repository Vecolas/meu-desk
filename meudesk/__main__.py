"""Linha de comando: `python -m meudesk` inicia; `python -m meudesk senha` troca a senha."""
import asyncio
import ctypes
import getpass
import logging
import sys
from logging.handlers import RotatingFileHandler

from aiohttp import web

from . import tela
from .auth import Cofre
from .config import DADOS, carregar


def _pedir_senha(cofre: Cofre) -> None:
    while True:
        senha = getpass.getpass("Crie a senha de acesso: ")
        if senha != getpass.getpass("Repita a senha: "):
            print("As senhas não coincidem.")
            continue
        try:
            cofre.definir_senha(senha)
        except ValueError as e:
            print(e)
            continue
        print("Senha salva.")
        return


def _erro_do_laco(laco: asyncio.AbstractEventLoop, contexto: dict) -> None:
    # Aparelho que some da rede gera isto no Windows; e rotina, e encheria o registro.
    if not isinstance(contexto.get("exception"), ConnectionResetError):
        laco.default_exception_handler(contexto)


async def _servir(cfg: dict, cofre: Cofre) -> None:
    from .servidor import Servidor

    asyncio.get_running_loop().set_exception_handler(_erro_do_laco)

    porta = cfg["servidor"]["porta"]
    corredor = web.AppRunner(Servidor(cfg, cofre).app(), access_log=None, shutdown_timeout=2)
    await corredor.setup()
    await web.TCPSite(corredor, "127.0.0.1", porta).start()
    logging.info("no ar em http://localhost:%d (administrador: %s)", porta, "sim" if tela.HOST_ELEVADO else "não")
    try:
        await asyncio.Event().wait()
    finally:
        await corredor.cleanup()


def main() -> None:
    DADOS.mkdir(parents=True, exist_ok=True)
    saidas: list[logging.Handler] = [RotatingFileHandler(DADOS / "meudesk.log", maxBytes=1_000_000,
                                                         backupCount=2, encoding="utf-8")]
    if sys.stderr:  # com pythonw nao existe console
        saidas.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=saidas, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cfg = carregar()
    cofre = Cofre(cfg["servidor"]["horas_ociosas"])
    if sys.argv[1:] == ["senha"]:
        _pedir_senha(cofre)
        return
    if not cofre.tem_senha:
        if not sys.stdin or not sys.stdin.isatty():
            logging.error("defina a senha antes: uv run python -m meudesk senha")
            raise SystemExit(1)
        _pedir_senha(cofre)
    tela.ativar_dpi()
    # O relogio padrao do Windows anda de 15 em 15 ms: cada espera curta viraria atraso.
    ctypes.windll.winmm.timeBeginPeriod(1)
    # Prioridade um degrau acima do normal, para o controle responder com o PC carregado.
    tela.k32.SetPriorityClass(ctypes.c_void_p(tela.k32.GetCurrentProcess()), 0x8000)
    tela.manter_acordado(cfg["servidor"]["impedir_suspensao"], False)
    try:
        asyncio.run(_servir(cfg, cofre))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
