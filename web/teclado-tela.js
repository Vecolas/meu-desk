// Teclado normal desenhado na tela, para o PC (o celular usa o do proprio aparelho).
// Decisao: desenho ABNT2 fixo. Cada tecla manda o CARACTERE, e o host acha a tecla certa
// no layout dele; por isso funciona mesmo que o PC remoto use outro layout.

const ESPERA_MS = 400, REPETE_MS = 45;
const ACENTOS = { '´': '\u0301', '`': '\u0300', '~': '\u0303', '^': '\u0302', '¨': '\u0308' };

// Tecla de texto: [code, normal, com Shift, largura]. Tecla de funcao: { code, rotulo, l }.
// Toda fileira soma 15 unidades, para as bordas alinharem.
const letras = s => [...s].map(c => ['Key' + c.toUpperCase(), c, c.toUpperCase()]);
const f = (code, rotulo, l = 1) => ({ code, rotulo, l });
const FILEIRAS = [
  [f('Escape', 'Esc', 1.5), ...[...Array(12)].map((_, i) => f(`F${i + 1}`, `F${i + 1}`)), f('Delete', 'Del', 1.5)],
  [['Backquote', "'", '"'], ...[...'1234567890'].map((c, i) => ['Digit' + c, c, '!@#$%¨&*()'[i]]),
    ['Minus', '-', '_'], ['Equal', '=', '+'], f('Backspace', 'Apagar', 2)],
  [f('Tab', 'Tab', 1.5), ...letras('qwertyuiop'), ['BracketLeft', '´', '`'], ['BracketRight', '[', '{'], ['Backslash', ']', '}', 1.5]],
  [f('CapsLock', 'Caps', 1.75), ...letras('asdfghjkl'), ['Semicolon', 'ç', 'Ç'], ['Quote', '~', '^'], f('Enter', 'Enter', 2.25)],
  [f('ShiftLeft', 'Shift'), ['IntlBackslash', '\\', '|'], ...letras('zxcvbnm'), ['Comma', ',', '<'], ['Period', '.', '>'],
    ['Slash', ';', ':'], ['IntlRo', '/', '?'], f('ArrowUp', '↑'), f('PageUp', 'PgUp')],
  [f('ControlLeft', 'Ctrl', 1.25), f('MetaLeft', 'Win', 1.25), f('AltLeft', 'Alt', 1.25), ['Space', ' ', ' ', 5.25],
    f('Home', 'Home'), f('End', 'End'), f('PageDown', 'PgDn'), f('ArrowLeft', '←'), f('ArrowDown', '↓'), f('ArrowRight', '→')],
];
const NOMES = { ArrowUp: 'Cima', ArrowDown: 'Baixo', ArrowLeft: 'Esquerda', ArrowRight: 'Direita' };

export class TecladoTela {
  // antesDeColar: manda o texto copiado aqui para o PC antes do Ctrl+V.
  constructor({ caixa, entrada, antesDeColar }) {
    Object.assign(this, { entrada, antesDeColar, caps: false, acento: '' });
    this.botoes = [];
    caixa.replaceChildren(...FILEIRAS.map(fileira => {
      const linha = document.createElement('div');
      linha.className = 'fileira';
      linha.append(...fileira.map(t => this._botao(t)));
      return linha;
    }));
    this.pintar();
  }

  _botao(t) {
    const b = document.createElement('button'), texto = Array.isArray(t);
    const code = texto ? t[0] : t.code;
    b.type = 'button';
    b.className = 'tecla';
    b.style.flexGrow = (texto ? t[3] : t.l) ?? 1;
    b.dataset.code = code;
    if (code === 'Space') b.setAttribute('aria-label', 'Espaço');
    if (!texto) {
      b.textContent = t.rotulo;
      if (NOMES[code]) b.setAttribute('aria-label', NOMES[code]);
      if (/^(Shift|Control|Alt|Meta)/.test(code)) b.dataset.mod = code;
    }
    const acao = () => texto ? this._texto(t) : this._funcao(code);
    const repete = !b.dataset.mod && code !== 'CapsLock' && !(texto && (t[1] in ACENTOS || t[2] in ACENTOS));
    let timer = 0;
    const parar = () => { clearTimeout(timer); timer = 0; };
    b.addEventListener('pointerdown', e => {
      if (e.button) return;
      b.setPointerCapture(e.pointerId);
      parar();
      // Com Ctrl, Alt ou Win preso nao repete: segurar demais colaria ou fecharia varias vezes.
      const combo = [...this.entrada.mods].some(m => m !== 'ShiftLeft');
      acao();
      if (!repete || combo) return;
      const de_novo = () => { acao(); timer = setTimeout(de_novo, REPETE_MS); };
      timer = setTimeout(de_novo, ESPERA_MS);
    });
    for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(ev, parar);
    b.addEventListener('click', e => { if (e.detail === 0) acao(); }); // Enter ou Espaco com foco no botao
    this.botoes.push({ b, t, texto, code });
    return b;
  }

  get _shift() { return this.entrada.mods.has('ShiftLeft'); }

  // Caps so vale para letra; em numero e sinal quem manda e o Shift.
  _caractere([code, normal, alto]) {
    const letra = code.startsWith('Key') || normal === 'ç';
    return this._shift !== (letra && this.caps) ? alto : normal;
  }

  _funcao(code) {
    if (code === 'CapsLock') { this.caps = !this.caps; return this.pintar(); }
    if (/^(Shift|Control|Alt|Meta)/.test(code)) return this.entrada.alternarMod(code);
    if (this.acento) {
      this.acento = '';
      this.pintar();
      if (code === 'Backspace' || code === 'Escape') return; // so desiste do acento
    }
    this.entrada.apertar(code);
  }

  async _texto(t) {
    const c = this._caractere(t), mods = this.entrada.mods;
    const combo = [...mods].some(m => m !== 'ShiftLeft');
    if (!combo && (this.acento || c in ACENTOS)) {
      if (this._shift) this.entrada.alternarMod('ShiftLeft');
      const antes = this.acento;
      this.acento = antes || c === ' ' ? '' : c;
      if (antes) {
        const junto = (c + ACENTOS[antes]).normalize('NFC');
        this.entrada.enviar(['t', c === ' ' ? antes : junto.length === 1 ? junto : antes + c]);
      }
      return this.pintar();
    }
    if (mods.has('ControlLeft') && c.toLowerCase() === 'v') await this.antesDeColar();
    this.entrada.apertar(t[0], c);
  }

  pintar() {
    for (const { b, t, texto, code } of this.botoes) {
      if (texto) {
        const c = this._caractere(t);
        if (code !== 'Space') b.textContent = c;
        b.setAttribute('aria-pressed', !!this.acento && c === this.acento);
      } else if (code === 'CapsLock') b.setAttribute('aria-pressed', this.caps);
    }
  }
}
