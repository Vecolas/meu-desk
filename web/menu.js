// Menu circular: botao flutuante que abre um disco dividido em fatias.
// Decisao: a fatia inteira e clicavel, ate a borda. Com o polegar e mais facil
// acertar uma direcao do que um alvo pequeno.

const DIAMETRO = 300, MIOLO = 34, VAO = 1.2, ARRASTO_PX = 8, MARGEM = 8;

export const icone = nome => `<svg class="ic" viewBox="0 0 20 20" aria-hidden="true"><use href="#i-${nome}"/></svg>`;

export class Menu {
  // itens() devolve [{ icone, rotulo, acao, ligado }]; area() devolve a altura livre, sem o teclado.
  // antes() pode gastar o toque com outra coisa (fechar o teclado): devolvendo true, o menu nao abre.
  constructor({ hub, disco, veu, itens, area, pos, moveu, antes }) {
    Object.assign(this, { hub, disco, veu, itens, area, pos, moveu });
    let inicio = null, arrastou = false;
    hub.addEventListener('pointerdown', e => {
      hub.setPointerCapture(e.pointerId);
      inicio = { x: e.clientX, y: e.clientY };
      arrastou = false;
    });
    hub.addEventListener('pointermove', e => {
      if (!inicio || this.aberto) return;
      if (!arrastou && Math.hypot(e.clientX - inicio.x, e.clientY - inicio.y) < ARRASTO_PX) return;
      arrastou = true;
      hub.classList.remove('solto');
      this.pos = { x: e.clientX / innerWidth, y: e.clientY / innerHeight };
      this.assentar();
    });
    const alternar = () => { if (this.aberto) this.fechar(); else if (!antes()) this.abrir(); };
    const fim = e => {
      if (!inicio) return;
      inicio = null;
      hub.classList.add('solto');
      if (arrastou) this.moveu(this.pos);
      else if (e.type === 'pointerup') alternar();
    };
    hub.addEventListener('pointerup', fim);
    hub.addEventListener('pointercancel', fim);
    // Abrir no pointerup, e nao no click: depois de um arraste o Chrome as vezes engole o click.
    // E o click do toque tem de morrer aqui, senao cairia na fatia que surgiu sob o dedo.
    hub.addEventListener('touchend', e => e.preventDefault(), { passive: false });
    hub.addEventListener('click', e => { if (e.detail === 0) alternar(); }); // Enter ou Espaco
    veu.addEventListener('pointerdown', e => { e.preventDefault(); this.fechar(); });
    this.assentar();
  }

  get aberto() { return !this.disco.hidden; }

  _por(x, y) { this.hub.style.left = x + 'px'; this.hub.style.top = y + 'px'; }

  // Guarda fracao da tela, nao pixels: girar o celular nao pode deixar o botao do lado de fora.
  assentar() {
    if (this.aberto) return this.abrir();
    const r = 26 + MARGEM, limite = (v, total) => Math.max(r, Math.min(total - r, v));
    this._por(limite(this.pos.x * innerWidth, innerWidth), limite(this.pos.y * innerHeight, this.area()));
  }

  abrir() {
    const D = Math.min(DIAMETRO, innerWidth - 2 * MARGEM, this.area() - 2 * MARGEM), R = D / 2;
    // Perto da borda o disco nao caberia: ele e o botao entram na tela e voltam ao fechar.
    const cabe = (v, total) => Math.max(R + MARGEM, Math.min(total - R - MARGEM, v));
    const cx = cabe(this.pos.x * innerWidth, innerWidth), cy = cabe(this.pos.y * innerHeight, this.area());
    const lista = this.itens(), fatia = 360 / lista.length;
    this.disco.replaceChildren(...lista.map((item, i) => {
      const meio = i * fatia - 90, b = document.createElement('button');
      const ponto = (grau, raio) => {
        const a = grau * Math.PI / 180;
        return [50 + raio * Math.cos(a), 50 + raio * Math.sin(a)];
      };
      const de = meio - fatia / 2 + VAO / 2, ate = meio + fatia / 2 - VAO / 2;
      const arco = [...Array(9)].map((_, k) => ponto(de + (ate - de) * k / 8, 75)); // passa da borda; o disco recorta
      b.style.clipPath = `polygon(${[[50, 50], ...arco].map(p => p.map(n => n.toFixed(2) + '%').join(' ')).join(',')})`;
      const s = document.createElement('span');
      const [x, y] = ponto(meio, 50 * (MIOLO / R + 1) / 2 + 1);
      s.style.left = x + '%';
      s.style.top = y + '%';
      s.innerHTML = icone(item.icone);
      s.append(item.rotulo);
      b.append(s);
      if (item.ligado !== undefined) b.setAttribute('aria-pressed', item.ligado);
      b.onclick = () => { this.fechar(); item.acao(); };
      return b;
    }));
    Object.assign(this.disco.style, { width: D + 'px', height: D + 'px', left: cx - R + 'px', top: cy - R + 'px' });
    this._por(cx, cy);
    this.disco.hidden = this.veu.hidden = false;
    this.hub.setAttribute('aria-expanded', true);
  }

  fechar() {
    if (!this.aberto) return;
    this.disco.hidden = this.veu.hidden = true;
    this.hub.setAttribute('aria-expanded', false);
    this.assentar();
  }
}
