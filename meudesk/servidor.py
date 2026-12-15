"""HTTP e WebSocket.

Decisao: escuta so em 127.0.0.1. Quem expoe e o `tailscale serve`, com HTTPS
(exigido pelo navegador para decodificar video, clipboard e teclado completo) e
so para aparelhos da sua rede Tailscale.
"""
import asyncio
import json
import logging
import os
import re
import secrets
import string
import time
from pathlib import Path
from urllib.parse import quote, urlparse

from aiohttp import WSCloseCode, web
from winpty import PtyProcess

from .audio import Audio
from .auth import Cofre
from .config import WEB, pasta_de_destino
from .sessao import ASSUMIDA, Sessao

log = logging.getLogger("meudesk.http")
SEM_ACESSO = 4401
SHELLS = {"powershell": ["powershell.exe", "-NoLogo"], "cmd": ["cmd.exe"]}
BILHETE_DURA = 60
RESERVADOS = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}
CSP = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; "
       "style-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; "
       "base-uri 'none'; frame-ancestors 'none'")


def _mesma_origem(req: web.Request) -> bool:
    origem = req.headers.get("Origin")
    return origem is not None and urlparse(origem).netloc == req.host


@web.middleware
async def _guarda(req: web.Request, handler):
    if (req.method != "GET" or req.path.startswith("/ws")) and not _mesma_origem(req):
        raise web.HTTPForbidden(text="origem recusada")
    resp = await handler(req)
    if not resp.prepared:
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers.setdefault("Cache-Control", "no-cache")
    return resp


def destino_livre(pasta: Path, nome: str) -> Path:
    """Nunca sobrescreve: foto.png vira foto (2).png."""
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome.replace("\\", "/").split("/")[-1]).strip(" .") or "arquivo"
    base, ext = os.path.splitext(nome)
    if base.split(".")[0].upper() in RESERVADOS:
        base = "_" + base
    alvo, n = pasta / (base + ext), 2
    while alvo.exists():
        alvo, n = pasta / f"{base} ({n}){ext}", n + 1
    return alvo


class Servidor:
    def __init__(self, cfg: dict, cofre: Cofre):
        self.cfg, self.cofre = cfg, cofre
        self.sessao: Sessao | None = None
        self.bilhetes: dict[str, tuple[Path, float]] = {}
        self.entrando = asyncio.Lock()

    def app(self) -> web.Application:
        app = web.Application(middlewares=[_guarda], client_max_size=1 << 20)
        app.add_routes([
            web.post("/api/entrar", self.entrar), web.post("/api/sair", self.sair),
            web.get("/api/arquivos", self.listar), web.post("/api/enviar", self.receber),
            web.post("/api/bilhete", self.bilhete), web.get("/api/baixar/{b}", self.baixar),
            web.get("/ws", self.ws_controle), web.get("/ws/terminal", self.ws_terminal),
            web.get("/ws/audio", self.ws_audio), web.get("/", self.inicio),
            web.static("/", WEB),
        ])
        return app

    async def inicio(self, _req: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "index.html")

    # ---- acesso
    def _token(self, req: web.Request) -> str:
        return req.headers.get("Authorization", "").removeprefix("Bearer ")

    def _exigir(self, req: web.Request) -> None:
        if not self.cofre.valida(self._token(req)):
            raise web.HTTPUnauthorized(text="sessao encerrada")

    async def entrar(self, req: web.Request) -> web.Response:
        # A trava impede testar varias senhas em paralelo antes de o bloqueio valer.
        async with self.entrando:
            if espera := self.cofre.espera():
                return web.json_response({"espera": espera}, status=429)
            try:
                senha = str((await req.json())["senha"])
            except (ValueError, KeyError, TypeError):
                raise web.HTTPBadRequest()
            if not await asyncio.to_thread(self.cofre.conferir, senha):
                log.warning("senha errada (%d seguidas)", self.cofre.erros)
                return web.json_response({"espera": self.cofre.espera()}, status=401)
            log.info("acesso liberado para %s", req.headers.get("Tailscale-User-Login", "acesso local"))
            return web.json_response({"token": self.cofre.abrir()})

    async def sair(self, req: web.Request) -> web.Response:
        self.cofre.fechar(self._token(req))
        return web.json_response({})

    async def _abrir_ws(self, req: web.Request) -> tuple[web.WebSocketResponse, dict | None]:
        """A primeira mensagem carrega o token: em URL ele iria parar em log e historico."""
        ws = web.WebSocketResponse(heartbeat=10, compress=False, max_msg_size=8 << 20)
        await ws.prepare(req)
        try:
            ola = json.loads(await ws.receive_str(timeout=5))
            if self.cofre.valida(ola["token"]):
                return ws, ola
        except (ValueError, TypeError, KeyError, asyncio.TimeoutError):
            pass
        await ws.close(code=SEM_ACESSO)
        return ws, None

    # ---- controle
    async def ws_controle(self, req: web.Request) -> web.WebSocketResponse:
        ws, ola = await self._abrir_ws(req)
        if ola is None:
            return ws
        if self.sessao and not self.sessao.ws.closed:
            # Reconexao automatica nao toma o controle de outro aparelho: se o aviso de
            # "assumida" se perdesse na rede, os dois ficariam se derrubando para sempre.
            if ola.get("volta") and self.sessao.token != ola["token"]:
                await ws.close(code=ASSUMIDA)
                return ws
            await self.sessao.ws.close(code=ASSUMIDA)
        sessao = self.sessao = Sessao(self.cfg, ws, ola["token"])
        if ola.get("perfil") in self.cfg["video"]["perfis"]:
            sessao.perfil = ola["perfil"]
        if isinstance(ola.get("tela"), int):
            sessao.atual = max(0, min(ola["tela"], len(sessao.telas) - 1))
        sessao.so_ver = bool(ola.get("soVer"))
        sessao.local.fisico = bool(ola.get("fisico"))
        try:
            await sessao.rodar()
        finally:
            if self.sessao is sessao:
                self.sessao = None
        return ws

    async def ws_audio(self, req: web.Request) -> web.WebSocketResponse:
        ws, ola = await self._abrir_ws(req)
        if ola is None:
            return ws
        laco, fila = asyncio.get_running_loop(), asyncio.Queue(maxsize=20)

        def por(p: bytes) -> None:
            if fila.full():  # som atrasado nao serve: joga fora o mais velho
                fila.get_nowait()
            fila.put_nowait(p)

        try:
            som = await asyncio.to_thread(Audio, self.cfg["audio"]["kbps"],
                                          lambda p: laco.call_soon_threadsafe(por, p))
        except Exception:
            log.exception("sem captura de audio")
            await ws.close(code=WSCloseCode.INTERNAL_ERROR)
            return ws

        async def mandar():
            try:
                while True:
                    await ws.send_bytes(await fila.get())
            except ConnectionError:
                return

        envio = asyncio.create_task(mandar())
        try:
            async for _ in ws:
                pass
        finally:
            envio.cancel()
            await asyncio.to_thread(som.encerrar)
        return ws

    async def ws_terminal(self, req: web.Request) -> web.WebSocketResponse:
        ws, ola = await self._abrir_ws(req)
        if ola is None:
            return ws
        comando = SHELLS.get(ola.get("shell"), SHELLS["powershell"])
        tam = (max(2, int(ola.get("linhas", 24))), max(10, int(ola.get("colunas", 80))))
        pty = await asyncio.to_thread(PtyProcess.spawn, comando, cwd=str(Path.home()), dimensions=tam)

        async def ler():
            try:
                while True:
                    if texto := await asyncio.to_thread(pty.read, 65536):
                        await ws.send_str(texto)
            except (EOFError, OSError):
                await ws.close()

        leitor = asyncio.create_task(ler())
        try:
            async for msg in ws:
                if msg.type != web.WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                if m[0] == "t":
                    await asyncio.to_thread(pty.write, str(m[1]))
                elif m[0] == "tam":
                    pty.setwinsize(max(2, int(m[1])), max(10, int(m[2])))
        except EOFError:
            pass
        finally:
            await asyncio.to_thread(pty.close, True)
            leitor.cancel()
        return ws

    # ---- arquivos
    async def listar(self, req: web.Request) -> web.Response:
        self._exigir(req)
        pedido = req.query.get("pasta", "")
        if pedido == "/":
            itens = [{"nome": f"{d}:\\", "pasta": True} for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
            return web.json_response({"pasta": "/", "acima": None, "itens": itens})
        pasta = Path(pedido) if pedido else pasta_de_destino(self.cfg)

        def ler():
            itens = []
            with os.scandir(pasta) as it:
                for e in it:
                    try:
                        eh = e.is_dir()
                        itens.append({"nome": e.name, "pasta": eh, "bytes": 0 if eh else e.stat().st_size})
                    except OSError:
                        continue
            return sorted(itens, key=lambda i: (not i["pasta"], i["nome"].lower()))

        try:
            itens = await asyncio.to_thread(ler)
        except OSError as e:
            return web.json_response({"erro": e.strerror or "Pasta inacessível"}, status=400)
        acima = "/" if pasta.parent == pasta else str(pasta.parent)
        return web.json_response({"pasta": str(pasta), "acima": acima, "itens": itens})

    async def receber(self, req: web.Request) -> web.Response:
        self._exigir(req)
        pasta = pasta_de_destino(self.cfg)
        nome = req.query.get("nome", "")
        parcial = pasta / f"{secrets.token_hex(8)}.parcial"
        try:
            with open(parcial, "xb") as f:
                async for bloco in req.content.iter_chunked(1 << 20):
                    await asyncio.to_thread(f.write, bloco)
            alvo = destino_livre(pasta, nome)
            os.rename(parcial, alvo)
        finally:
            parcial.unlink(missing_ok=True)
        return web.json_response({"caminho": str(alvo)})

    async def bilhete(self, req: web.Request) -> web.Response:
        """Download e navegacao comum, sem cabecalho de token: troca por um codigo de uso unico."""
        self._exigir(req)
        caminho = Path((await req.json())["caminho"])
        if not caminho.is_file():
            raise web.HTTPNotFound()
        agora = time.monotonic()
        self.bilhetes = {b: v for b, v in self.bilhetes.items() if v[1] > agora}
        b = secrets.token_urlsafe(24)
        self.bilhetes[b] = (caminho, agora + BILHETE_DURA)
        return web.json_response({"b": b})

    async def baixar(self, req: web.Request) -> web.StreamResponse:
        caminho, fim = self.bilhetes.pop(req.match_info["b"], (None, 0))
        if caminho is None or fim < time.monotonic():
            raise web.HTTPNotFound()
        return web.FileResponse(caminho, headers={
            "Cache-Control": "no-store", "Content-Type": "application/octet-stream",
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(caminho.name, safe='')}"})
