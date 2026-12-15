// Toca o som com uma reserva curta. Se a rede soltar um acumulo de uma vez,
// joga fora o excesso em vez de ficar atrasado para sempre.
const ALVO = 48000 * 0.04, MAXIMO = 48000 * 0.12;

registerProcessor('som', class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.fila = [];
    this.total = 0;
    this.pos = 0;
    this.tocando = false;
    this.port.onmessage = e => {
      this.fila.push(e.data);
      this.total += e.data[0].length;
      if (this.total > MAXIMO) while (this.total > ALVO && this.fila.length > 1) this._tirar();
    };
  }

  _tirar() {
    this.total -= this.fila.shift()[0].length - this.pos;
    this.pos = 0;
  }

  process(_, [saida]) {
    if (!this.tocando && this.total < ALVO) return true;
    this.tocando = true;
    for (let i = 0; i < saida[0].length; i++) {
      const b = this.fila[0];
      if (!b) { this.tocando = false; break; }
      saida[0][i] = b[0][this.pos];
      if (saida[1]) saida[1][i] = b[1][this.pos];
      this.pos++;
      this.total--;
      if (this.pos === b[0].length) { this.fila.shift(); this.pos = 0; }
    }
    return true;
  }
});
