"""Uma pessoa controlando o PC: liga o WebSocket a video, entrada e clipboard.

Decisao: so existe um controlador por vez. Quem entra depois assume, e o
anterior e avisado, em vez de dois mouses brigando.

Com o PC bloqueado, video e entrada passam para o ajudante (canal.Elo), que tem a mesma
interface de Video; sem ajudante instalado, o aparelho so recebe o aviso.
"""
import asyncio
import json
import logging
import platform
import threading
import time

from aiohttp import web

from . import canal, tela
from .entrada import Entrada
from .video import Video, agora_us

log = logging.getLogger("meudesk.sessao")
ASSUMIDA = 4001
CURSOR_HZ = 120


class Sessao:
    def __init__(self, cfg: dict, ws: web.WebSocketResponse, token: str):
        self.cfg, self.ws, self.token = cfg, ws, token
        self.laco = asyncio.get_running_loop()
        self.saida: asyncio.Queue = asyncio.Queue()
        self.local = Entrada()
        self.telas = tela.monitores()
        self.atual = 0
        self.perfil = cfg["video"]["perfil_inicial"]
        self.so_ver = False
        self.video: Video | canal.Elo | None = None
        self.seguro = False
        self.tela_antes: int | None = None  # a que estava aberta quando o PC bloqueou
        self.troca = asyncio.Lock()
        self.fim = threading.Event()
        self.clip_visto = tela.versao_clip()

    @property
    def elo(self) -> canal.Elo | None:
        return self.video if isinstance(self.video, canal.Elo) else None

    @property
    def entrada(self) -> Entrada | canal.EntradaRemota:
        elo = self.elo
        return elo.entrada if elo else self.local

    # ---- saida (chamavel de qualquer thread)
    def emitir(self, dado) -> None:
        if not self.fim.is_set():
            self.laco.call_soon_threadsafe(self.saida.put_nowait, dado)

    async def _escrever(self) -> None:
        while True:
            dado = await self.saida.get()
            try:
                if isinstance(dado, bytes):
                    await self.ws.send_bytes(dado)
                else:
                    await self.ws.send_str(json.dumps(dado))
            except ConnectionError:
                return  # o laco de leitura percebe a queda e encerra a sessao

    def _estado(self) -> dict:
        perfis = {k: p["nome"] for k, p in self.cfg["video"]["perfis"].items()}
        return {"t": "estado", "maquina": platform.node(), "telas": self.telas, "tela": self.atual,
                "perfis": perfis, "perfil": self.perfil, "soVer": self.so_ver, "fisico": self.entrada.fisico}

    async def _ligar_video(self) -> None:
        async with self.troca:
            velho, self.video = self.video, None
            if velho:
                await asyncio.to_thread(velho.encerrar)
            if self.fim.is_set():
                return
            seguro = tela.impedimento() == "seguro"
            if seguro != self.seguro:
                self.seguro = seguro
                self.local.soltar_tudo()
                if seguro:  # o campo do PIN aparece no monitor principal, que e o primeiro
                    self.tela_antes, self.atual = self.atual, 0
                elif self.tela_antes is not None:
                    self.atual, self.tela_antes = self.tela_antes, None
            self.atual = min(self.atual, len(self.telas) - 1)
            self.emitir(self._estado())
            monitor, perfil = self.telas[self.atual], self.cfg["video"]["perfis"][self.perfil]
            if seguro:
                try:
                    self.video = await asyncio.to_thread(canal.Elo, self.cfg["video"], monitor, perfil,
                                                         self.local.fisico, self.emitir, self._religar)
                    log.info("tela segura pelo ajudante")
                    return
                except FileNotFoundError:
                    pass  # ajudante nao instalado
                except OSError as e:
                    log.warning("ajudante indisponivel: %s", e)
            self.video = Video(self.cfg, monitor, perfil, self.emitir)
            self.video.start()

    def _religar(self) -> None:
        """Chamavel de qualquer thread."""
        if not self.fim.is_set():
            asyncio.run_coroutine_threadsafe(self._ligar_video(), self.laco)

    def _vigiar(self) -> None:
        """Cursor, clipboard, monitores e bloqueios do Windows."""
        tela.manter_acordado(self.cfg["servidor"]["impedir_suspensao"], True)
        antes, aviso, lento = None, None, 0.0
        while not self.fim.wait(1 / CURSOR_HZ):
            try:
                c = None if self.elo else tela.cursor()
                m = self.telas[self.atual]
                if c and (c, m["nome"]) != antes:
                    antes = (c, m["nome"])
                    self.emitir({"t": "cursor", "x": c[0] - m["x"], "y": c[1] - m["y"], "f": c[2]})
                if time.monotonic() < lento:
                    continue
                lento = time.monotonic() + 0.4
                if (v := tela.versao_clip()) != self.clip_visto:
                    self.clip_visto = v
                    if (texto := tela.ler_clip()) is not None:
                        self.emitir({"t": "clip", "texto": texto})
                novo = tela.impedimento()
                if (novo == "seguro") != self.seguro or (self.seguro and not self.elo and canal.existe()):
                    self._religar()
                    self.fim.wait(0.5)  # da tempo de trocar antes de conferir de novo
                if self.elo:
                    novo = ""
                if novo != aviso:
                    aviso = novo
                    self.emitir({"t": "aviso", "qual": novo})
                telas = tela.monitores()
                if telas and telas != self.telas:
                    self.atual = min(self.atual, len(telas) - 1)
                    self.telas = telas
                    self._religar()
                if isinstance(video := self.video, Video):  # o ajudante manda o dele
                    self.emitir({"t": "rede", "mbps": round(video.bps / 1e6, 1), "codec": video.codec})
            except Exception:
                log.exception("vigia")
                self.fim.wait(1)

    # ---- entrada
    async def _tratar(self, m: list) -> None:
        tipo, *a = m
        e = self.entrada
        if tipo == "ack":
            if self.video:
                self.video.confirmar(int(a[0]), int(a[1]))
        elif tipo == "ping":
            self.emitir({"t": "pong", "c": a[0], "h": agora_us()})
        elif tipo == "chave":
            if self.video:
                self.video.chave()
        elif tipo == "pausa":
            if self.video:
                self.video.pausar(bool(a[0]))
        elif tipo == "tela":
            if 0 <= int(a[0]) < len(self.telas):
                self.atual = int(a[0])
                await self._ligar_video()
        elif tipo == "perfil":
            if a[0] in self.cfg["video"]["perfis"]:
                self.perfil = a[0]
                await self._ligar_video()
        elif tipo == "soVer":
            e.soltar_tudo()
            self.so_ver = bool(a[0])
        elif tipo == "fisico":
            e.soltar_tudo()
            e.fisico = self.local.fisico = bool(a[0])
        elif tipo == "solta":
            e.soltar_tudo()
        elif self.so_ver:
            return
        elif tipo == "m":
            t = self.telas[self.atual]
            x = min(max(float(a[0]), 0), 1) * t["l"]
            y = min(max(float(a[1]), 0), 1) * t["a"]
            e.mover(t["x"] + min(int(x), t["l"] - 1), t["y"] + min(int(y), t["a"] - 1))
        elif tipo == "r":
            e.mover_relativo(float(a[0]), float(a[1]))
        elif tipo == "b":
            e.botao(int(a[0]), bool(a[1]))
        elif tipo == "w":
            e.roda(float(a[0]), float(a[1]))
        elif tipo == "k":
            e.tecla(str(a[0]), str(a[1]), bool(a[2]))
        elif tipo == "t":
            e.texto(str(a[0]))
        elif tipo == "atalho":
            e.atalho([str(n) for n in a[0]])
        elif tipo == "clip":
            await asyncio.to_thread(tela.gravar_clip, str(a[0])[:tela.CLIP_MAXIMO])
            self.clip_visto = tela.versao_clip()  # nao devolver o texto a quem acabou de mandar

    async def rodar(self) -> None:
        # Um toque minimo no mouse acorda o monitor que estiver desligado.
        self.entrada.mover_relativo(1, 0)
        self.entrada.mover_relativo(-1, 0)
        escritor = asyncio.create_task(self._escrever())
        vigia = threading.Thread(target=self._vigiar, daemon=True, name="vigia")
        vigia.start()
        try:
            await self._ligar_video()
            async for msg in self.ws:
                if msg.type != web.WSMsgType.TEXT:
                    continue
                try:
                    await self._tratar(json.loads(msg.data))
                except (ValueError, TypeError, IndexError, OverflowError):
                    log.warning("mensagem invalida do tipo %.12r", msg.data[:12])
        finally:
            self.fim.set()
            self.entrada.soltar_tudo()
            escritor.cancel()
            async with self.troca:
                if self.video:
                    await asyncio.to_thread(self.video.encerrar)
