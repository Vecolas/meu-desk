// Decodifica H.264 com WebCodecs e desenha no canvas.
// Decisao: cada quadro e desenhado assim que sai do decodificador, sem buffer de
// suavizacao; e o buffer que um <video> comum teria que cria o atraso.

export class Video {
  constructor(canvas, { enviar, desenhou }) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false, desynchronized: true });
    this.enviar = enviar;
    this.desenhou = desenhou;
    this.diferenca = null; // relogio do host menos o daqui, em us
    this.melhorPing = Infinity;
    this.reiniciar();
  }

  static async suportado() {
    if (!window.isSecureContext || !('VideoDecoder' in window)) return false;
    const r = await VideoDecoder.isConfigSupported({ codec: 'avc1.64002a' }).catch(() => null);
    return !!r?.supported;
  }

  reiniciar() {
    if (this.dec && this.dec.state !== 'closed') this.dec.close();
    this.dec = null;
    this.codec = '';
    this.esperando = true;
    this.quadros = 0;
    this.bytes = 0;
    this.atraso = null;
    this.inicio = performance.now();
  }

  _configurar(dados) {
    // O SPS vem logo no inicio do quadro-chave; seus 3 primeiros bytes formam o nome do codec.
    let i = 0;
    while (i < 200 && !(dados[i] === 0 && dados[i + 1] === 0 && dados[i + 2] === 1 && (dados[i + 3] & 31) === 7)) i++;
    const hex = [4, 5, 6].map(n => dados[i + n].toString(16).padStart(2, '0')).join('');
    const codec = 'avc1.' + hex;
    if (this.dec?.state === 'configured' && this.codec === codec) return;
    if (this.dec && this.dec.state !== 'closed') this.dec.close();
    this.codec = codec;
    this.dec = new VideoDecoder({ output: f => this._desenhar(f), error: e => this._falhou(e) });
    this.dec.configure({ codec, optimizeForLatency: true, hardwareAcceleration: 'no-preference' });
  }

  _falhou(e) {
    console.error('decodificador', e);
    this.dec = null;
    this.esperando = true;
    this.enviar(['chave']);
  }

  receber(buffer) {
    const v = new DataView(buffer);
    const chave = v.getUint8(1) === 1, seq = v.getUint32(2, true), captura = Number(v.getBigUint64(6, true));
    this.enviar(['ack', seq, this.dec?.decodeQueueSize ?? 0]);
    this.bytes += buffer.byteLength;
    if (this.esperando && !chave) return;
    const dados = new Uint8Array(buffer, 14);
    try {
      if (chave) { this._configurar(dados); this.esperando = false; }
      this.dec.decode(new EncodedVideoChunk({ type: chave ? 'key' : 'delta', timestamp: captura, data: dados }));
    } catch (e) { this._falhou(e); }
  }

  _desenhar(f) {
    const c = this.canvas;
    if (c.width !== f.displayWidth || c.height !== f.displayHeight) {
      c.width = f.displayWidth;
      c.height = f.displayHeight;
      this.desenhou();
    }
    this.ctx.drawImage(f, 0, 0);
    // O primeiro segundo inclui ligar o codificador e distorceria a media.
    if (this.diferenca !== null && performance.now() - this.inicio > 1000) {
      const ms = (performance.now() * 1000 + this.diferenca - f.timestamp) / 1000;
      this.atraso = this.atraso === null ? ms : this.atraso * 0.9 + ms * 0.1;
    }
    this.quadros++;
    f.close();
  }

  pong(enviado, host) {
    const agora = performance.now() * 1000, ida = agora - enviado;
    // So a melhor amostra acerta o relogio; amostra lenta traria o proprio atraso junto.
    this.melhorPing = Math.min(this.melhorPing * 1.02, ida);
    if (ida <= this.melhorPing * 1.1) this.diferenca = host - (enviado + ida / 2);
    return ida / 1000;
  }
}
