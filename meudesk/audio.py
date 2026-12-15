"""Captura o som que sai do PC (loopback WASAPI) e manda em Opus de 10 ms."""
import logging
from fractions import Fraction

import av
import numpy as np
import pyaudiowpatch as pa

log = logging.getLogger("meudesk.audio")
TAXA = 48000
QUADRO = TAXA // 100


class Audio:
    def __init__(self, kbps: int, emitir):
        self.emitir = emitir
        self.pa = pa.PyAudio()
        try:
            disp = self.pa.get_default_wasapi_loopback()
            self.canais, self.taxa = disp["maxInputChannels"], int(disp["defaultSampleRate"])
            c = av.CodecContext.create("libopus", "w")
            c.sample_rate, c.layout, c.format, c.bit_rate = TAXA, "stereo", "s16", kbps * 1000
            c.time_base = Fraction(1, TAXA)
            c.options = {"application": "lowdelay", "frame_duration": "10"}
            c.open()
            self.codec = c
            self.conv = av.AudioResampler(format="s16", layout="stereo", rate=TAXA)
            self.fila = av.AudioFifo()
            self.fluxo = self.pa.open(format=pa.paInt16, channels=self.canais, rate=self.taxa, input=True,
                                      input_device_index=disp["index"], frames_per_buffer=self.taxa // 100,
                                      stream_callback=self._chegou)
        except Exception:
            self.pa.terminate()
            raise

    def _chegou(self, dados, _n, _tempo, _estado):
        try:
            som = np.frombuffer(dados, "<i2").reshape(-1, self.canais)
            # Em 5.1/7.1 os dois primeiros canais sao esquerda e direita.
            som = som[:, :2] if self.canais >= 2 else np.repeat(som, 2, axis=1)
            q = av.AudioFrame.from_ndarray(np.ascontiguousarray(som).reshape(1, -1), "s16", "stereo")
            q.sample_rate = self.taxa
            for r in self.conv.resample(q):
                r.pts = None
                self.fila.write(r)
            while (bloco := self.fila.read(QUADRO)) is not None:
                for p in self.codec.encode(bloco):
                    self.emitir(bytes(p))
        except Exception:
            log.exception("audio parou")
            return None, pa.paAbort
        return None, pa.paContinue

    def encerrar(self) -> None:
        try:
            self.fluxo.stop_stream()
            self.fluxo.close()
        finally:
            self.pa.terminate()
