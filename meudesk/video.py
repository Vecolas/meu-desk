"""Captura um monitor e transmite H.264 com o menor atraso possivel.

Decisao: atraso vale mais que qualidade. Nunca existe fila de quadros: se a rede
nao confirmou os ultimos, o proximo nem e capturado (pular DEPOIS de codificar
quebraria a imagem, porque cada quadro depende do anterior). Quando a fila da
rede cresce, o bitrate cai; quando ela some, ele volta.

Fila nao e oscilacao: Wi-Fi e 4G variam 100 ms sem congestionamento nenhum. So ha
fila quando ate o MENOR atraso recente sobe, porque ai nenhum pacote passa rapido.

Pacote: tipo(1)=1 | chave(1) | seq(4) | captura em us(8) | H.264 Annex B.
"""
import logging
import math
import struct
import threading
import time
from collections import deque
from fractions import Fraction

import av
import dxcam
import numpy as np
from av.video.frame import PictureType

log = logging.getLogger("meudesk.video")
CABECALHO = struct.Struct("<BBIQ")
JANELA_FILA = 0.6  # segundos observados para achar o menor atraso recente
JANELA_VAZAO = 0.3
OSCILACAO_MAXIMA = 0.15  # confirmacao atrasada alem disto (s) e fila, e nao oscilacao
ESPERA_TELA_MS = 8  # quanto o Windows segura a captura ate a tela mudar
BT709, FAIXA_TV = 1, 1  # codigos do FFmpeg
GOP_INFINITO = 1_000_000  # quadro-chave so sob pedido: eles sao grandes e causam soluco

CODECS = [
    ("h264_nvenc", "nv12", {"preset": "p3", "tune": "ull", "rc": "cbr", "zerolatency": "1",
                            "delay": "0", "bf": "0", "forced-idr": "1"}),
    # Sem AMF: nos testes ele ignorou tanto quadro-chave sob demanda quanto troca de bitrate.
    ("libx264", "yuv420p", {"preset": "ultrafast", "tune": "zerolatency", "forced-idr": "1"}),
]


def agora_us() -> int:
    return time.perf_counter_ns() // 1000


class _Esperando:
    """Faz AcquireNextFrame dormir ate a tela mudar. A dxcam pede espera zero, e
    perguntar mil vezes por segundo gastava quase meio nucleo com a tela parada."""

    def __init__(self, real):
        self._real = real

    def AcquireNextFrame(self, _espera, *resto):
        return self._real.AcquireNextFrame(ESPERA_TELA_MS, *resto)

    def __getattr__(self, nome):
        return getattr(self._real, nome)


def _abrir_camera(nome: str):
    def achar():
        fabrica = getattr(dxcam, "__factory")
        for d, saidas in enumerate(fabrica.outputs):
            for s, saida in enumerate(saidas):
                if saida.devicename == nome:
                    return d, s
        return None

    onde = achar()
    if onde is None:  # monitor ligado depois que o host subiu: redescobre
        tipo = type(getattr(dxcam, "__factory"))
        type(tipo)._instances.pop(tipo, None)
        setattr(dxcam, "__factory", tipo())
        onde = achar()
    if onde is None:
        raise RuntimeError(f"monitor {nome} nao encontrado")
    return dxcam.create(device_idx=onde[0], output_idx=onde[1], output_color="BGRA")


class Codificador:
    def __init__(self, largura: int, altura: int, fps: int, bps: int):
        erros = []
        for nome, formato, opcoes in CODECS:
            try:
                c = av.CodecContext.create(nome, "w")
                c.width, c.height, c.pix_fmt = largura, altura, formato
                c.time_base = Fraction(1, 1_000_000)
                c.framerate = fps
                c.bit_rate = bps
                c.gop_size = GOP_INFINITO
                c.max_b_frames = 0
                # Sem declarar a cor o navegador adivinha, e os tons saem trocados.
                c.colorspace = c.color_primaries = c.color_trc = BT709
                c.color_range = FAIXA_TV
                c.options = opcoes
                c.open()
                break
            except Exception as e:
                erros.append(f"{nome}: {e}")
        else:
            raise RuntimeError("nenhum codificador H.264 abriu: " + "; ".join(erros))
        self.c, self.nome, self.formato = c, nome, formato
        self.tamanho = (largura, altura)

    def codificar(self, imagem: np.ndarray, pts: int, chave: bool) -> tuple[bytes, bool]:
        q = av.VideoFrame.from_ndarray(imagem, "bgra")
        largura, altura = self.tamanho
        # NV12 ja reduzido custa menos da metade da CPU de mandar BGRA para a placa converter.
        q = q.reformat(width=largura, height=altura, format=self.formato, interpolation="FAST_BILINEAR",
                       dst_colorspace="ITU709", dst_color_range="MPEG")
        q.pts = pts
        q.pict_type = PictureType.I if chave else PictureType.NONE
        pacotes = self.c.encode(q)
        return b"".join(bytes(p) for p in pacotes), any(p.is_keyframe for p in pacotes)


class Video(threading.Thread):
    def __init__(self, cfg: dict, monitor: dict, perfil: dict, emitir, antes_de_capturar=None):
        super().__init__(daemon=True, name="video")
        self.cfg, self.monitor, self.perfil, self.emitir = cfg, monitor, perfil, emitir
        self.antes_de_capturar = antes_de_capturar  # roda na thread da captura
        self.parar = threading.Event()
        self.pausado = False
        self.pedir_chave = True
        self.bps = int(perfil["mbps"] * 1e6)
        self.trava = threading.Lock()
        self.voando: dict[int, tuple[float, int]] = {}  # seq -> (instante do envio, bytes)
        self.entregas: deque[tuple[float, int]] = deque()  # (instante da confirmacao, bytes)
        self.seq = 0
        self.rtts: deque[tuple[float, float]] = deque()
        self.fila_ms = 0.0
        self.rtt_alto = 0.05
        self.atrasado_no_aparelho = False
        self.ajuste_em = 0.0
        self.codec = ""

    # ---- chamado pelo servidor
    def confirmar(self, seq: int, fila_do_aparelho: int) -> None:
        t = time.perf_counter()
        with self.trava:
            envio = self.voando.pop(seq, None)
            if envio is None:
                return
            rtt = t - envio[0]
            self.entregas.append((t, envio[1]))
            while t - self.entregas[0][0] > JANELA_VAZAO:
                self.entregas.popleft()
            self.rtts.append((t, rtt))
            while t - self.rtts[0][0] > 10:
                self.rtts.popleft()
            recentes = [r for q, r in self.rtts if t - q <= JANELA_FILA]
            self.fila_ms = (min(recentes) - self._rtt_base()) * 1000
            self.rtt_alto = max(recentes)
            self.atrasado_no_aparelho = fila_do_aparelho > 3

    def chave(self) -> None:
        self.pedir_chave = True

    def pausar(self, v: bool) -> None:
        self.pausado = v
        self.pedir_chave = True

    def _rtt_base(self) -> float:
        return min((r for _, r in self.rtts), default=0.05)

    # ---- laco
    def _mais_antigo(self, t: float) -> float:
        """Ha quanto tempo o quadro mais antigo espera confirmacao (os seqs entram em ordem)."""
        return t - next(iter(self.voando.values()))[0] if self.voando else 0.0

    def _grave(self, t: float) -> bool:
        return self._mais_antigo(t) > self._rtt_base() + OSCILACAO_MAXIMA

    def _pode_enviar(self, t: float) -> bool:
        with self.trava:
            # Sem fila, o limite cobre o pior atraso recente, para a oscilacao nao segurar
            # quadros; com fila, aperta para o minimo e deixa a rede esvaziar.
            rtt = self._rtt_base() if self._grave(t) else max(self.rtt_alto, self._rtt_base())
            return len(self.voando) < math.ceil(rtt * self.perfil["fps"]) + 3

    def _ajustar(self, t: float) -> None:
        v = self.cfg["video"]
        with self.trava:
            grave = self._grave(t)
            vazao = sum(b for q, b in self.entregas if t - q <= JANELA_VAZAO) * 8 / JANELA_VAZAO
        if t < self.ajuste_em:
            return
        if grave:
            # Desce de uma vez para o que a rede entregou. So aqui: sem fila grave a vazao
            # medida e apenas o que NOS mandamos, e segui-la prenderia o bitrate embaixo.
            novo, espera = min(self.bps * 0.7, max(vazao * 0.8, self.bps * 0.25)), 0.3
        elif self.fila_ms > v["fila_maxima_ms"] or self.atrasado_no_aparelho:
            novo, espera = self.bps * 0.85, 0.5
        elif self.fila_ms < v["fila_maxima_ms"] * 0.7:
            novo, espera = self.bps * 1.15, 0.5
        else:
            return
        self.bps = int(max(v["mbps_minimo"] * 1e6, min(self.perfil["mbps"] * 1e6, novo)))
        self.ajuste_em = t + espera

    def _tamanho(self, imagem: np.ndarray) -> tuple[int, int]:
        altura, largura = imagem.shape[:2]
        alvo = self.perfil["altura"]
        if alvo and alvo < altura:
            largura, altura = largura * alvo / altura, alvo
        return int(largura) & ~1, int(altura) & ~1  # H.264 4:2:0 exige lados pares

    def run(self) -> None:
        while not self.parar.is_set():
            cam = None
            try:
                if self.antes_de_capturar:
                    self.antes_de_capturar()
                cam = _abrir_camera(self.monitor["nome"])
                self._transmitir(cam)
            except Exception:
                # Tela de bloqueio, troca de resolucao e UAC derrubam a captura: tenta de novo.
                log.exception("captura caiu; tentando de novo")
                self.parar.wait(0.7)
            finally:
                if cam is not None:
                    cam.release()

    def _transmitir(self, cam) -> None:
        cod: Codificador | None = None
        origem: tuple | None = None
        ultimo = None
        refino = 0
        intervalo = 1 / self.perfil["fps"]
        proximo = time.perf_counter()
        duplicador = None
        pts = 0
        while not self.parar.is_set():
            t = time.perf_counter()
            if self.pausado:
                self.parar.wait(0.05)
                continue
            if t < proximo:
                time.sleep(min(proximo - t, 0.004))
                continue
            if not self._pode_enviar(t):
                self._ajustar(t)  # rede parada tambem conta: nao espera a proxima confirmacao
                time.sleep(0.001)
                continue
            if cam._duplicator is not duplicador:  # a dxcam recria este objeto quando a tela muda
                duplicador = cam._duplicator
                duplicador.duplicator = _Esperando(duplicador.duplicator)
            img = cam.grab(copy=False)
            captura = agora_us()
            # accumulated_frames == 0 e so o mouse que mexeu; a imagem e a mesma.
            mudou = img is not None and (ultimo is None or cam._duplicator.accumulated_frames > 0)
            if mudou and ultimo is not None:
                # Conta o atraso desde que o Windows mostrou o quadro, e nao desde que o pegamos.
                exibido = duplicador.latest_frame_ticks * 1_000_000 // duplicador.performance_frequency
                captura = min(captura, exibido)
            captura = pts = max(captura, pts + 1)
            if img is not None:
                ultimo = img
            if mudou:
                refino = self.cfg["video"]["quadros_de_refino"]
            elif ultimo is not None and self.pedir_chave:
                refino = max(refino, 1)
            elif refino > 0 and ultimo is not None:
                refino -= 1
            else:
                continue
            self._ajustar(t)
            if cod is None or origem != ultimo.shape:
                origem = ultimo.shape
                cod = Codificador(*self._tamanho(ultimo), self.perfil["fps"], self.bps)
                self.codec = cod.nome
                self.pedir_chave = True
                log.info("codificando %s em %dx%d com %s", self.monitor["nome"], *cod.tamanho, cod.nome)
            if cod.c.bit_rate != self.bps:
                cod.c.bit_rate = self.bps
            chave, self.pedir_chave = self.pedir_chave, False
            dados, eh_chave = cod.codificar(ultimo, captura, chave)
            proximo = max(proximo + intervalo, t + intervalo * 0.5)
            if not dados:
                self.pedir_chave |= chave
                continue
            self.seq += 1
            with self.trava:
                self.voando[self.seq] = (time.perf_counter(), len(dados))
            self.emitir(CABECALHO.pack(1, eh_chave, self.seq, captura) + dados)

    def encerrar(self) -> None:
        self.parar.set()
        self.join(3)
