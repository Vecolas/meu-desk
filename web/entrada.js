// Mouse, teclado e trackpad.
// Decisoes:
// - Toque: a tela inteira e um trackpad. O dedo move o cursor a partir de onde o
//   cursor esta, nao importa onde o dedo encostou.
// - O cursor do toque anda aqui na hora e o host e avisado em seguida; esperar a
//   volta da rede e o que daria sensacao de atraso.

const TOQUE_MS = 220, SEGURAR_MS = 420, FOLGA_PX = 9, RODA_POR_PX = 2.5, DONO_LOCAL_MS = 350;
const ESTICAR_ATE = 1.3; // acima disto a imagem ficaria deformada demais: volta a ter barras
const MASCARA = [1, 4, 2, 8, 16]; // bit de cada botao em event.buttons
const MAC = /Mac|iPhone|iPad/.test(navigator.platform);
const SEMENTE = ' '.repeat(24); // texto invisivel para o Backspace do celular ter o que apagar

export class Entrada {
  constructor({ palco, canvas, cursor, teclado, enviar, remoto, aoColar, mudouMods }) {
    Object.assign(this, { palco, canvas, cursor, teclado, enviar, remoto, aoColar, mudouMods });
    this.pos = { x: 0, y: 0 };      // cursor em pixels do monitor remoto
    this.zoom = 'cheia';
    this.veloz = 1.5;
    this.forma = 'default';
    this.segurando = false;         // botao "Segurar clique"
    this.mods = new Set();          // modificadores presos da barra de teclas
    this.usoLocal = 0;
    this.mouseX = 0.5; this.mouseY = 0.5;
    this.dedos = new Map();
    this.espera = null;             // teclas retidas enquanto o clipboard viaja
    this.altura = innerHeight;
    this._ligarPonteiro();
    this._ligarTeclado();
  }

  get toque() { return document.body.classList.contains('toque'); }

  // ---- enquadramento
  arrumar() {
    const t = this.remoto();
    if (!t || !this.canvas.width) return;
    const L = innerWidth, A = this.altura;
    const caber = Math.min(L / t.l, A / t.a);
    const cheia = this.zoom === 'cheia';
    const s = this.escala = this.zoom === 'real' ? 1 / devicePixelRatio : caber * (cheia ? 1 : this.zoom);
    // "cheia" estica um pouco para ocupar a janela toda; no celular em pe isso nao faria sentido.
    const estica = cheia && Math.max(L / t.l, A / t.a) / caber <= ESTICAR_ATE;
    const sx = this.sx = estica ? L / t.l : s, sy = this.sy = estica ? A / t.a : s;
    const eixo = (total, tam, foco, fracao) => {
      const sobra = total - tam;
      if (sobra >= 0) return sobra / 2;
      // Com zoom, o toque segue o cursor; no PC a vista acompanha a posicao do mouse.
      return this.toque ? Math.min(0, Math.max(sobra, total / 2 - foco)) : sobra * fracao;
    };
    this.ox = eixo(L, t.l * sx, this.pos.x * sx, this.mouseX);
    this.oy = eixo(A, t.a * sy, this.pos.y * sy, this.mouseY);
    this.canvas.style.transform =
      `translate(${this.ox}px,${this.oy}px) scale(${t.l * sx / this.canvas.width},${t.a * sy / this.canvas.height})`;
    const mostra = this.toque || this.outro || document.pointerLockElement === this.palco;
    this.cursor.style.display = mostra ? 'block' : 'none';
    this.cursor.style.transform = `translate(${this.ox + this.pos.x * sx}px,${this.oy + this.pos.y * sy}px)`;
    this.palco.style.cursor = this.forma === 'none' || this.toque ? 'default' : this.forma;
  }

  cursorRemoto(x, y, forma) {
    this.forma = forma;
    // Enquanto a pessoa mexe, quem manda e a posicao daqui: a do host chega velha.
    if (performance.now() - this.usoLocal > DONO_LOCAL_MS) {
      // Alguem esta mexendo no mouse la no PC: mostra por onde ele anda.
      this.outro = Math.hypot(x - this.pos.x, y - this.pos.y) > 3 || this.outro;
      this.pos = { x, y };
    }
    this.arrumar();
  }

  _mandarPos() {
    const t = this.remoto();
    this.enviar(['m', (this.pos.x + 0.5) / t.l, (this.pos.y + 0.5) / t.a]);
  }

  _andar(dx, dy) {
    const t = this.remoto();
    if (!t) return;
    const ganho = this.veloz * (1 + Math.min(Math.hypot(dx, dy) / 12, 1.8)) / this.escala * 0.6;
    this.pos.x = Math.min(t.l - 1, Math.max(0, this.pos.x + dx * ganho));
    this.pos.y = Math.min(t.a - 1, Math.max(0, this.pos.y + dy * ganho));
    this.usoLocal = performance.now();
    this._mandarPos();
    this.arrumar();
  }

  clicar(b) { this.enviar(['b', b, 1]); this.enviar(['b', b, 0]); }

  alternarSegurar(v = !this.segurando) {
    if (v === this.segurando) return v;
    this.segurando = v;
    this.enviar(['b', 0, v ? 1 : 0]);
    return v;
  }

  // ---- ponteiro
  _ligarPonteiro() {
    const p = this.palco;
    const separar = (toque, mouse) => e => {
      e.preventDefault();
      (e.pointerType === 'touch' ? toque : mouse).call(this, e);
    };
    p.addEventListener('pointerdown', separar(this._dedoDesce, this._mouseDesce));
    p.addEventListener('pointerup', separar(this._dedoSobe, this._mouseSobe));
    p.addEventListener('pointercancel', separar(this._dedoSobe, this._mouseSobe));
    p.addEventListener('pointermove', separar(this._dedoMove, this._mouseMove));
    p.addEventListener('contextmenu', e => e.preventDefault());
    p.addEventListener('wheel', e => {
      e.preventDefault();
      const u = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? 800 : 1.2;
      this.enviar(['w', e.deltaX * u, -e.deltaY * u]);
    }, { passive: false });
    document.addEventListener('pointerlockchange', () => this.arrumar());
  }

  _mouseMove(e) {
    // Com um botao ja apertado, os outros nao geram pointerdown: chegam aqui.
    if (e.type === 'pointermove' && e.button >= 0) this.enviar(['b', e.button, e.buttons & MASCARA[e.button] ? 1 : 0]);
    if (document.pointerLockElement === this.palco) {
      this.enviar(['r', e.movementX, e.movementY]);
      return;
    }
    const t = this.remoto();
    if (!t || !this.escala) return;
    if (this.outro) { this.outro = false; this.arrumar(); }
    this.mouseX = e.clientX / innerWidth;
    this.mouseY = e.clientY / this.altura;
    if (this.zoom !== 'cheia' && this.zoom !== 1) this.arrumar();
    this.pos = { x: (e.clientX - this.ox) / this.sx, y: (e.clientY - this.oy) / this.sy };
    this.usoLocal = performance.now();
    this.enviar(['m', this.pos.x / t.l, this.pos.y / t.a]);
  }

  _mouseDesce(e) {
    this.palco.setPointerCapture(e.pointerId);
    this.focar();
    if (this.prender && document.pointerLockElement !== this.palco) this.palco.requestPointerLock();
    else this._mouseMove(e);
    this.enviar(['b', e.button, 1]);
  }

  _mouseSobe(e) { this.enviar(['b', e.button, 0]); }

  _dedoDesce(e) {
    this.palco.setPointerCapture(e.pointerId);
    this.dedos.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.dedos.size === 1) {
      const g = this.gesto = { inicio: performance.now(), max: 1, andou: 0, modo: 'mover', sobra: 0 };
      g.relogio = setTimeout(() => {
        // Segurar parado arma o arraste: mover arrasta, soltar sem mover e clique direito.
        g.modo = 'armado';
        navigator.vibrate?.(25);
      }, SEGURAR_MS);
    } else if (this.gesto) {
      const g = this.gesto;
      clearTimeout(g.relogio);
      if (g.modo === 'arrastando') this.enviar(['b', 0, 0]);
      g.max = Math.max(g.max, this.dedos.size);
      g.modo = 'varios';
      g.base = null;
    }
  }

  _dedoMove(e) {
    const d = this.dedos.get(e.pointerId), g = this.gesto;
    if (!d || !g) return;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    d.x = e.clientX; d.y = e.clientY;
    g.andou += Math.hypot(dx, dy);
    if (g.modo === 'varios') return this._doisDedos();
    if (g.max > 1 || g.andou < FOLGA_PX) return;
    clearTimeout(g.relogio);
    if (g.modo === 'armado') { g.modo = 'arrastando'; this.enviar(['b', 0, 1]); }
    this._andar(dx, dy);
  }

  _doisDedos() {
    if (this.dedos.size < 2) return;
    const [a, b] = [...this.dedos.values()], g = this.gesto;
    const agora = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, dist: Math.hypot(a.x - b.x, a.y - b.y) };
    if (!g.base) { g.base = { ...agora, zoom: +this.zoom || 1 }; g.ult = agora; g.tipo = ''; return; }
    const abriu = Math.abs(agora.dist - g.base.dist), correu = Math.hypot(agora.x - g.base.x, agora.y - g.base.y);
    if (!g.tipo && Math.max(abriu, correu) > 14) { g.tipo = abriu > correu ? 'zoom' : 'rolar'; g.ult = agora; }
    if (g.tipo === 'zoom') {
      this.zoom = Math.min(6, Math.max(1, g.base.zoom * agora.dist / g.base.dist));
      this.arrumar();
    } else if (g.tipo === 'rolar') {
      this.enviar(['w', (g.ult.x - agora.x) * RODA_POR_PX, (agora.y - g.ult.y) * RODA_POR_PX]);
    }
    g.ult = agora;
  }

  _dedoSobe(e) {
    this.dedos.delete(e.pointerId);
    const g = this.gesto;
    if (!g || this.dedos.size) return;
    this.gesto = null;
    clearTimeout(g.relogio);
    if (g.modo === 'arrastando') return this.enviar(['b', 0, 0]);
    if (e.type === 'pointercancel') return;
    if (g.modo === 'armado') return this.clicar(2);
    const rapido = performance.now() - g.inicio < TOQUE_MS + (g.max > 1 ? 120 : 0);
    if (rapido && g.andou < FOLGA_PX * g.max && !g.tipo) {
      if (g.max === 1 && this.segurando) return this.aoSoltarSegurar?.();
      this.clicar(g.max === 1 ? 0 : g.max === 2 ? 2 : 1);
    }
  }

  // ---- teclado
  focar() { if (!this.toque) this.teclado.focus({ preventScroll: true }); }

  alternarTeclado() {
    if (document.activeElement === this.teclado) { this.teclado.blur(); return; }
    this._semear();
    this.teclado.focus({ preventScroll: true });
  }

  _semear() {
    this.teclado.value = this.antes = this.toque ? SEMENTE : '';
    this.teclado.setSelectionRange(this.antes.length, this.antes.length);
  }

  _despachar(m) { this.espera ? this.espera.push(m) : this.enviar(m); }

  alternarMod(code) {
    this.mods.has(code) ? this.mods.delete(code) : this.mods.add(code);
    this.mudouMods(this.mods);
  }

  // Digita uma tecla com os modificadores presos e depois os solta, como no AnyDesk.
  apertar(code, key = code) {
    const mods = [...this.mods];
    for (const m of mods) this.enviar(['k', m, m, 1]);
    this.enviar(['k', code, key, 1]);
    this.enviar(['k', code, key, 0]);
    for (const m of mods.reverse()) this.enviar(['k', m, m, 0]);
    if (mods.length) { this.mods.clear(); this.mudouMods(this.mods); }
  }

  _texto(s) {
    if (!s) return;
    if (this.mods.size) { for (const c of s) this.mods.size ? this.apertar('', c) : this._despachar(['t', c]); }
    else this._despachar(['t', s]);
  }

  _ligarTeclado() {
    const meu = e => !e.target.closest?.('.painel, #entrada, #barra, #dock, #hub, #disco') && !this.palco.hidden;
    const nome = e => MAC && e.code.startsWith('Meta') ? e.code.replace('Meta', 'Control') : e.code;

    addEventListener('keydown', e => {
      if (!meu(e)) return;
      // Teclado virtual e composicao (acento, IME): o texto pronto chega pelo evento "input".
      if (e.isComposing || e.keyCode === 229 || (!e.code && e.key.length === 1)) return;
      if (e.key === 'Dead') { this.acento = true; return; }
      if (this.acento && e.key.length === 1) { this.acento = false; return; }
      if (!/^(Shift|Alt|Control|Meta)/.test(e.key)) this.acento = false;
      e.preventDefault();
      const colar = (e.ctrlKey || (MAC && e.metaKey)) && !e.altKey && e.key.toLowerCase() === 'v';
      if (colar && !e.repeat && !this.espera) {
        this.espera = [];
        this.aoColar().finally(() => {
          const fila = this.espera;
          this.espera = null;
          fila.forEach(this.enviar);
        });
      }
      if (this.mods.size && e.key.length === 1) return this.apertar(e.code, e.key);
      this._despachar(['k', nome(e), e.key, 1]);
    }, true);

    addEventListener('keyup', e => {
      if (!meu(e) || e.keyCode === 229) return;
      e.preventDefault();
      // No Mac a letra solta com Cmd apertado nunca avisa que subiu.
      this._despachar(MAC && e.code.startsWith('Meta') ? ['solta'] : ['k', nome(e), e.key, 0]);
    }, true);

    this.teclado.addEventListener('input', e => {
      if (!this.toque) {
        if (e.isComposing) return;
        this._texto(this.teclado.value);
        this._semear();
        return;
      }
      // O corretor do celular reescreve palavras inteiras: manda so a diferenca.
      const novo = this.teclado.value, velho = this.antes ?? '';
      let i = 0;
      while (i < novo.length && i < velho.length && novo[i] === velho[i]) i++;
      for (let n = [...velho.slice(i)].length; n > 0; n--) this.apertar('Backspace');
      this._texto(novo.slice(i));
      this.antes = novo;
      if (!e.isComposing && (novo.length < 8 || novo.length > 400 || novo.endsWith('\n'))) this._semear();
    });
    this.teclado.addEventListener('compositionend', () => { if (!this.toque) { this._texto(this.teclado.value); this._semear(); } });

    const soltar = () => { this.enviar(['solta']); this.segurando = false; this.aoPerderFoco?.(); };
    addEventListener('blur', soltar);
  }
}
