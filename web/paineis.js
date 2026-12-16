// Terminal, arquivos, som e atalhos.
const $ = id => document.getElementById(id);
export const urlWs = c => `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${c}`;

// [combinacao, o que faz, teclas...]
export const ATALHOS = {
  'Edição': [
    ['Ctrl C', 'Copiar', 'ControlLeft', 'KeyC'], ['Ctrl V', 'Colar', 'ControlLeft', 'KeyV'],
    ['Ctrl X', 'Recortar', 'ControlLeft', 'KeyX'], ['Ctrl S', 'Salvar', 'ControlLeft', 'KeyS'],
    ['Ctrl Z', 'Desfazer', 'ControlLeft', 'KeyZ'], ['Ctrl Y', 'Refazer', 'ControlLeft', 'KeyY'],
    ['Ctrl A', 'Marcar tudo', 'ControlLeft', 'KeyA'], ['Ctrl F', 'Localizar', 'ControlLeft', 'KeyF'],
    ['Alt V', 'Colar imagem', 'AltLeft', 'KeyV'], ['Shift Tab', 'Voltar campo', 'ShiftLeft', 'Tab'],
    ['Tab', 'Avançar', 'Tab'], ['Enter', 'Confirmar', 'Enter'], ['Esc', 'Cancelar', 'Escape'],
  ],
  'Tela': [
    ['Print', 'Copiar tela', 'PrintScreen'], ['Alt Print', 'Copiar janela', 'AltLeft', 'PrintScreen'],
    ['Win Shift S', 'Recortar área', 'MetaLeft', 'ShiftLeft', 'KeyS'], ['F11', 'Tela cheia', 'F11'],
  ],
  'Janelas': [
    ['Alt Tab', 'Trocar janela', 'AltLeft', 'Tab'], ['Alt F4', 'Fechar janela', 'AltLeft', 'F4'],
    ['Win', 'Iniciar', 'MetaLeft'], ['Win D', 'Área de trabalho', 'MetaLeft', 'KeyD'],
    ['Win E', 'Explorador', 'MetaLeft', 'KeyE'], ['Win R', 'Executar', 'MetaLeft', 'KeyR'],
    ['Win Tab', 'Ver todas', 'MetaLeft', 'Tab'], ['Win ←', 'À esquerda', 'MetaLeft', 'ArrowLeft'],
    ['Win →', 'À direita', 'MetaLeft', 'ArrowRight'], ['Win ↑', 'Maximizar', 'MetaLeft', 'ArrowUp'],
    ['Ctrl Shift Esc', 'Tarefas', 'ControlLeft', 'ShiftLeft', 'Escape'],
  ],
  'Guias': [
    ['Ctrl T', 'Nova guia', 'ControlLeft', 'KeyT'], ['Ctrl W', 'Fechar guia', 'ControlLeft', 'KeyW'],
    ['Ctrl Tab', 'Próxima guia', 'ControlLeft', 'Tab'], ['F5', 'Atualizar', 'F5'],
  ],
  'Som': [
    ['Pausar', 'Mídia', 'MediaPlayPause'], ['Mudo', 'Volume', 'AudioVolumeMute'],
    ['Vol −', 'Abaixar', 'AudioVolumeDown'], ['Vol +', 'Aumentar', 'AudioVolumeUp'],
  ],
};

export class Terminal {
  constructor(token) { this.token = token; }

  abrir() {
    if (this.ws && this.ws.readyState <= 1) { this.ajuste.fit(); this.x.focus(); return; }
    this.fechar();
    const x = this.x = new window.Terminal({ fontSize: 14, cursorBlink: true, scrollback: 5000,
      theme: { background: getComputedStyle(document.documentElement).getPropertyValue('--fundo').trim() },
      fontFamily: 'Cascadia Mono, Consolas, "Roboto Mono", monospace' });
    this.ajuste = new window.FitAddon.FitAddon();
    x.loadAddon(this.ajuste);
    x.open($('xterm'));
    this.ajuste.fit();
    const ws = this.ws = new WebSocket(urlWs('/ws/terminal'));
    ws.onopen = () => ws.send(JSON.stringify({ token: this.token(), shell: $('shell').value, linhas: x.rows, colunas: x.cols }));
    ws.onmessage = e => x.write(e.data);
    ws.onclose = () => x.write('\r\n\x1b[90m[terminal encerrado]\x1b[0m\r\n');
    const mandar = m => ws.readyState === 1 && ws.send(JSON.stringify(m));
    x.onData(t => mandar(['t', t]));
    x.onResize(t => mandar(['tam', t.rows, t.cols]));
    // Ctrl+C copia quando ha texto selecionado; sem selecao, interrompe o programa.
    x.attachCustomKeyEventHandler(e => {
      if (e.type === 'keydown' && e.ctrlKey && e.code === 'KeyC' && x.hasSelection()) {
        navigator.clipboard.writeText(x.getSelection());
        x.clearSelection();
        return false;
      }
      return !(e.ctrlKey && e.code === 'KeyV'); // deixa o navegador colar
    });
    this.olho = new ResizeObserver(() => $('xterm').offsetWidth && this.ajuste.fit());
    this.olho.observe($('xterm'));
    x.focus();
  }

  fechar() {
    this.olho?.disconnect();
    this.ws?.close();
    this.x?.dispose();
    this.ws = this.x = null;
  }
}

const tamanho = b => b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB`
  : b < 1073741824 ? `${(b / 1048576).toFixed(1)} MB` : `${(b / 1073741824).toFixed(2)} GB`;

export class Arquivos {
  constructor(token, avisar) { this.token = token; this.avisar = avisar; }

  _cab() { return { Authorization: 'Bearer ' + this.token() }; }

  async abrir(pasta = this.pasta ?? '') {
    const r = await fetch('/api/arquivos?pasta=' + encodeURIComponent(pasta), { headers: this._cab() });
    const d = await r.json().catch(() => ({ erro: 'Não foi possível abrir a pasta.' }));
    if (d.erro) return this.avisar(d.erro);
    this.pasta = d.pasta;
    $('pasta').textContent = d.pasta === '/' ? 'Unidades' : d.pasta;
    const linha = (nome, info, acao) => {
      const li = document.createElement('li'), b = document.createElement('button');
      b.className = 'bt bt-quieto';
      for (const t of [nome, info]) { const s = document.createElement('span'); s.textContent = t; b.append(s); }
      b.onclick = acao;
      li.append(b);
      return li;
    };
    const junta = n => d.pasta === '/' ? n : d.pasta.replace(/\\?$/, '\\') + n;
    $('lista').replaceChildren(
      ...(d.acima ? [linha('..', '', () => this.abrir(d.acima))] : []),
      ...d.itens.map(i => i.pasta ? linha(i.nome, 'pasta', () => this.abrir(junta(i.nome)))
        : linha(i.nome, tamanho(i.bytes), () => this.baixar(junta(i.nome)))));
  }

  async baixar(caminho) {
    const r = await fetch('/api/bilhete', { method: 'POST', headers: { ...this._cab(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ caminho }) });
    if (!r.ok) return this.avisar('Não foi possível baixar o arquivo.');
    const url = new URL('/api/baixar/' + (await r.json()).b, location.href).href;
    // O codigo vale uma vez so: no app Android quem baixa e o sistema, nao a pagina.
    if (window.MeuDeskApp) {
      this.avisar('Baixando para a pasta Downloads.');
      return window.MeuDeskApp.baixar(url, caminho.split('\\').pop());
    }
    const a = document.createElement('a');
    a.href = url;
    a.download = '';
    a.click();
  }

  enviar(lista) {
    return [...lista].reduce((antes, f) => antes.then(() => new Promise(pronto => {
      const x = new XMLHttpRequest(); // fetch nao informa o progresso do envio
      x.open('POST', '/api/enviar?nome=' + encodeURIComponent(f.name));
      x.setRequestHeader('Authorization', 'Bearer ' + this.token());
      x.upload.onprogress = e => this.avisar(`Enviando ${f.name}: ${Math.round(100 * e.loaded / e.total)}%`);
      x.onload = () => { this.avisar(x.status === 200 ? `Salvo em ${JSON.parse(x.response).caminho}` : `Falha ao enviar ${f.name}.`); pronto(); };
      x.onerror = () => { this.avisar(`Falha ao enviar ${f.name}.`); pronto(); };
      x.send(f);
    })), Promise.resolve()).then(() => { if (!$('arquivos').hidden) this.abrir(); });
  }
}

export class Som {
  constructor(token) { this.token = token; }

  async ligar() {
    this.desligar();
    const ctx = this.ctx = new AudioContext({ sampleRate: 48000, latencyHint: 'interactive' });
    await ctx.audioWorklet.addModule('som-worklet.js');
    if (this.ctx !== ctx) return;
    const no = new AudioWorkletNode(ctx, 'som', { outputChannelCount: [2] });
    no.connect(ctx.destination);
    const dec = this.dec = new AudioDecoder({
      output: a => {
        const canais = [0, 1].map(c => {
          const f = new Float32Array(a.numberOfFrames);
          a.copyTo(f, { planeIndex: c, format: 'f32-planar' });
          return f;
        });
        a.close();
        no.port.postMessage(canais, canais.map(c => c.buffer));
      },
      error: e => console.error('som', e),
    });
    dec.configure({ codec: 'opus', sampleRate: 48000, numberOfChannels: 2 });
    const ws = this.ws = new WebSocket(urlWs('/ws/audio'));
    ws.binaryType = 'arraybuffer';
    let t = 0;
    ws.onopen = () => ws.send(JSON.stringify({ token: this.token() }));
    ws.onmessage = e => {
      if (dec.state === 'configured') dec.decode(new EncodedAudioChunk({ type: 'key', timestamp: t += 10000, data: e.data }));
    };
  }

  desligar() {
    this.ws?.close();
    if (this.dec && this.dec.state !== 'closed') this.dec.close();
    this.ctx?.close();
    this.ws = this.dec = this.ctx = null;
  }
}
