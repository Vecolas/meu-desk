// Conexao e interface.
// Decisao: o token fica so nesta variavel. Queda de rede reconecta sem perguntar;
// fechar ou recarregar o app apaga a variavel e a senha volta a ser pedida. No celular ela
// pode vir preenchida (cofre.js), mas conectar continua sendo um toque da pessoa: entrar
// sozinho tiraria o controle de outro aparelho so por abrir o app.
import { Video } from './video.js';
import { Entrada } from './entrada.js';
import * as cofre from './cofre.js';
import { Menu } from './menu.js';
import { TecladoTela } from './teclado-tela.js';
import { ATALHOS, Arquivos, Som, Terminal, urlWs } from './paineis.js';

const $ = id => document.getElementById(id);
const nativo = window.MeuDeskApp; // so existe dentro do app Android
document.body.classList.toggle('app', !!nativo);
const AVISOS = {
  seguro: 'O PC está na tela de bloqueio ou num aviso de administrador. Para controlar essa tela daqui, instale o ajudante com instalar.ps1 no PC.',
  admin: 'A janela em foco roda como administrador e ignora o controle. Instale o host com instalar.ps1 para liberar.',
};
// Preferencias (nunca a senha) sobrevivem entre aberturas.
const pref = Object.assign({ perfil: null, tela: 0, veloz: 1.5, clip: true, fisico: false },
  JSON.parse(localStorage.getItem('meudesk') || '{}'));
const guardar = () => localStorage.setItem('meudesk', JSON.stringify(pref));

let token = null, ws = null, estado = null, tentativa = 0, rtt = 0, clipPendente = null, sumir = 0, trava = null, gravador = null;
const pegarToken = () => token;
const enviar = m => { if (ws?.readyState === 1) ws.send(JSON.stringify(m)); };

document.body.classList.toggle('toque', matchMedia('(pointer: coarse)').matches);

function avisar(texto, fixo = false) {
  clearTimeout(sumir);
  $('aviso').textContent = texto;
  $('aviso').hidden = !texto;
  if (texto && !fixo) sumir = setTimeout(() => { $('aviso').hidden = true; }, 4000);
}

let menu = null, tecladoTela = null;
// Antes de Entrada, que captura todas as teclas: com o menu aberto, Esc fecha o menu e nao vai para o PC.
addEventListener('keydown', e => {
  if (e.key === 'Escape' && menu?.aberto) { e.preventDefault(); e.stopImmediatePropagation(); menu.fechar(); }
}, true);

const entrada = new Entrada({
  palco: $('palco'), canvas: $('tela'), cursor: $('cursor'), teclado: $('teclado'), enviar,
  remoto: () => estado?.telas[estado.tela],
  aoColar: mandarClip,
  mudouMods: mods => {
    document.querySelectorAll('[data-mod]').forEach(b => b.setAttribute('aria-pressed', mods.has(b.dataset.mod)));
    tecladoTela?.pintar();
  },
});
entrada.veloz = pref.veloz;
const video = new Video($('tela'), { enviar, desenhou: () => entrada.arrumar() });
const terminal = new Terminal(pegarToken), arquivos = new Arquivos(pegarToken, avisar), som = new Som(pegarToken);

// ---- acesso
// Pelo aparelho, e nao pelo modo toque: notebook com tela de toque nao e celular.
const celular = !!nativo || /Android|iPhone|iPad/.test(navigator.userAgent);
async function preencherSenha() {
  if (!celular) return;
  $('l-lembrar').hidden = false;
  const s = await cofre.lembrada().catch(() => '');
  $('lembrar').checked = !!s;
  if (s && !$('senha').value) $('senha').value = s;
}
preencherSenha();
$('lembrar').onchange = e => { if (!e.target.checked) cofre.esquecer().catch(() => {}); };

$('entrada').onsubmit = async e => {
  e.preventDefault();
  const senha = $('senha').value;
  $('erro').textContent = '';
  if (!await Video.suportado()) {
    $('erro').textContent = window.isSecureContext ? 'Este navegador não decodifica o vídeo. Use o Chrome ou o Edge atualizado.'
      : 'Abra pelo endereço https do Tailscale; sem HTTPS o navegador bloqueia o vídeo.';
    return;
  }
  try {
    const r = await fetch('/api/entrar', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ senha }) });
    const d = await r.json();
    if (!r.ok) {
      $('erro').textContent = d.espera ? `Muitas tentativas. Espere ${d.espera} s.` : 'Senha incorreta.';
      $('senha').select();
      return;
    }
    token = d.token;
    if (celular && $('lembrar').checked) cofre.lembrar(senha).catch(() => avisar('Não consegui guardar a senha neste celular.'));
    $('senha').value = '';
    $('entrada').hidden = true;
    $('palco').hidden = $('barra').hidden = $('medidor').hidden = $('hub').hidden = false;
    medir();
    conectar();
    entrada.focar();
  } catch { $('erro').textContent = 'O PC não respondeu.'; }
};

function voltarAoInicio(motivo) {
  token = null;
  ws?.close();
  terminal.fechar();
  som.desligar();
  $('som').checked = false;
  trava?.release();
  document.querySelectorAll('.painel').forEach(p => { p.hidden = true; });
  menu.fechar();
  dock(null);
  $('palco').hidden = $('barra').hidden = $('medidor').hidden = $('hub').hidden = true;
  $('entrada').hidden = false;
  preencherSenha();
  $('erro').textContent = motivo;
  avisar('');
}

// ---- conexao
function conectar(volta = false) {
  const s = ws = new WebSocket(urlWs('/ws'));
  s.binaryType = 'arraybuffer';
  video.reiniciar();
  s.onopen = () => {
    tentativa = 0;
    avisar('');
    s.send(JSON.stringify({ token, volta, perfil: pref.perfil, tela: pref.tela, soVer: $('sover').checked, fisico: pref.fisico }));
    if (document.hidden) enviar(['pausa', true]);
    navigator.wakeLock?.request('screen').then(w => { trava = w; }, () => {});
  };
  s.onmessage = e => typeof e.data === 'string' ? tratar(JSON.parse(e.data)) : video.receber(e.data);
  s.onclose = e => {
    if (s !== ws || !token) return;
    if (e.code === 4001) return voltarAoInicio('Outro aparelho assumiu o controle.');
    if (e.code === 4401) return voltarAoInicio('O acesso expirou. Entre de novo.');
    avisar('Conexão perdida. Reconectando…', true);
    setTimeout(() => token && conectar(true), Math.min(4000, 300 * 2 ** tentativa++));
  };
}

function tratar(m) {
  if (m.t === 'cursor') entrada.cursorRemoto(m.x, m.y, m.f);
  else if (m.t === 'pong') rtt = video.pong(m.c, m.h);
  else if (m.t === 'estado') { estado = m; video.esperando = true; desenharEstado(); entrada.arrumar(); }
  else if (m.t === 'rede') estado && Object.assign(estado, { mbps: m.mbps, codec: m.codec });
  else if (m.t === 'aviso') avisar(AVISOS[m.qual] ?? '', true);
  else if (m.t === 'clip' && pref.clip) { clipPendente = m.texto; receberClip(); }
}

function irParaTela(i) { pref.tela = i; guardar(); enviar(['tela', i]); entrada.focar(); }

function desenharEstado() {
  document.title = `${estado.maquina} | Meu Desk`;
  $('telas').replaceChildren(...estado.telas.map((t, i) => {
    const b = document.createElement('button');
    b.className = 'bt';
    b.textContent = `Tela ${i + 1}`;
    b.title = `${t.l} × ${t.a}`;
    b.setAttribute('aria-pressed', i === estado.tela);
    b.onclick = () => irParaTela(i);
    return b;
  }));
  $('perfil').replaceChildren(...Object.entries(estado.perfis).map(([k, n]) => new Option(n, k, false, k === estado.perfil)));
}

// ---- texto copiado
async function receberClip() {
  if (clipPendente === null || !document.hasFocus()) return; // o navegador so aceita com a pagina em foco
  try { nativo ? nativo.copiar(clipPendente) : await navigator.clipboard.writeText(clipPendente); ultimoClip = clipPendente; clipPendente = null; } catch { /* tenta no proximo foco */ }
}
let ultimoClip = null;
async function mandarClip() {
  if (!pref.clip || clipPendente !== null) return;
  // Sem limite, o pedido de permissao do navegador seguraria o Ctrl+V.
  const limite = new Promise(r => setTimeout(r, 1500, null));
  const texto = nativo ? nativo.colar() : await Promise.race([navigator.clipboard.readText().catch(() => null), limite]);
  if (texto && texto !== ultimoClip) { ultimoClip = texto; enviar(['clip', texto]); }
}
addEventListener('focus', receberClip);
addEventListener('pointerdown', receberClip, true);

// ---- barra
const recolher = v => { $('barra').classList.toggle('recolhida', v); $('alca').setAttribute('aria-expanded', !v); };
$('alca').onclick = () => recolher(!$('barra').classList.contains('recolhida'));

const acoes = {
  sair() {
    fetch('/api/sair', { method: 'POST', headers: { Authorization: 'Bearer ' + token } }).catch(() => {});
    voltarAoInicio('');
  },
  async cheia() {
    if (document.fullscreenElement) return document.exitFullscreen();
    await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
    // Em tela cheia o Chrome entrega Alt+Tab, Win e Esc para ca em vez de usa-los.
    navigator.keyboard?.lock?.().catch(() => {});
    entrada.focar();
  },
  teclado() {
    if (modoDock === 'tela') dock(null);
    else if (entrada.toque) entrada.alternarTeclado();
    else { dock('tela'); entrada.focar(); }
  },
  atalhos() { dock(modoDock === 'atalhos' ? null : 'atalhos'); },
};
document.querySelectorAll('[data-acao]').forEach(b => { b.onclick = () => acoes[b.dataset.acao](); });

// Segurar o foco no campo evita que o teclado do celular feche a cada toque num botao.
for (const id of ['barra', 'dock', 'hub', 'disco']) for (const ev of ['pointerdown', 'mousedown']) {
  $(id).addEventListener(ev, e => { if (document.activeElement === $('teclado')) e.preventDefault(); });
}

// ---- teclados: 'teclado' (o do celular, com a fileira de Ctrl, Alt...), 'tela' (o desenhado, no PC) e 'atalhos'
let modoDock = null;
function dock(modo) {
  modoDock = modo;
  $('dock').hidden = !modo;
  $('teclas').hidden = modo !== 'teclado';
  $('atalhos').hidden = modo !== 'atalhos';
  $('teclado-tela').hidden = modo !== 'tela';
  $('hub').querySelector('use').setAttribute('href', modo ? '#i-baixar' : '#i-menu');
  $('hub').setAttribute('aria-label', modo ? 'Fechar teclado' : 'Menu');
  for (const [acao, ligado] of [['atalhos', modo === 'atalhos'], ['teclado', modo === 'tela']]) {
    document.querySelector(`#barra [data-acao=${acao}]`).setAttribute('aria-pressed', ligado);
  }
  // Ctrl esquecido ligado num teclado fechado estragaria a proxima tecla, sem nada na tela avisando.
  if (!modo && entrada.mods.size) { entrada.mods.clear(); entrada.mudouMods(entrada.mods); }
  if (modo === 'atalhos' && entrada.toque) $('teclado').blur();
  medir();
}
$('teclado').onfocus = () => { if (entrada.toque) dock('teclado'); };
$('teclado').onblur = () => { if (modoDock === 'teclado') dock(null); };

const pintarSegurar = () => $('hub').classList.toggle('ligado', entrada.segurando);
entrada.aoSoltarSegurar = () => { entrada.alternarSegurar(false); pintarSegurar(); };
entrada.aoPerderFoco = pintarSegurar;
document.querySelectorAll('[data-mod]').forEach(b => { b.onclick = () => entrada.alternarMod(b.dataset.mod); });
document.querySelectorAll('[data-tecla]').forEach(b => { b.onclick = () => entrada.apertar(b.dataset.tecla); });

tecladoTela = new TecladoTela({ caixa: $('fileiras'), entrada, antesDeColar: () => mandarClip() });

// ---- menu circular
menu = new Menu({
  hub: $('hub'), disco: $('disco'), veu: $('veu'),
  pos: pref.hub ?? { x: 0.94, y: 0.72 },
  moveu: p => { pref.hub = p; guardar(); },
  antes: () => {
    if (!modoDock) return false;
    if (modoDock === 'teclado') $('teclado').blur(); // o blur fecha a fileira junto
    else dock(null);
    return true;
  },
  area: () => $('medidor').offsetTop, // acima do medidor, dos atalhos e do teclado
  itens: () => {
    const n = estado?.telas.length ?? 1, i = estado?.tela ?? 0;
    return [
      { icone: 'teclado', rotulo: 'Teclado', acao: acoes.teclado, ligado: modoDock === 'teclado' || modoDock === 'tela' },
      { icone: 'atalhos', rotulo: 'Atalhos', acao: acoes.atalhos, ligado: modoDock === 'atalhos' },
      n > 1 && { icone: 'tela', rotulo: `Ir à tela ${(i + 1) % n + 1}`, acao: () => irParaTela((i + 1) % n) },
      entrada.toque && { icone: 'direito', rotulo: 'Direito', acao: () => entrada.clicar(2) },
      entrada.toque && { icone: 'segurar', rotulo: 'Segurar', acao: () => { entrada.alternarSegurar(); pintarSegurar(); }, ligado: entrada.segurando },
      !entrada.toque && !nativo && { icone: 'cheia', rotulo: 'Tela cheia', acao: acoes.cheia },
      { icone: 'terminal', rotulo: 'Terminal', acao: () => mostrar('terminal') },
      { icone: 'arquivos', rotulo: 'Arquivos', acao: () => mostrar('arquivos') },
      { icone: 'opcoes', rotulo: 'Opções', acao: () => mostrar('opcoes') },
    ].filter(Boolean);
  },
});

let tecladoApp = 0, tecladoAntes = 0;
window.tecladoDoApp = px => { tecladoApp = px; medir(); };
function medir() {
  const v = window.visualViewport;
  const teclado = Math.max(tecladoApp, innerHeight - v.height - v.offsetTop, 0);
  // Fechar pelo botao Voltar esconde o teclado mas deixa o foco: sem isto o proximo toque em "Teclado" nao abriria.
  const fechou = tecladoAntes > 80 && teclado < 20;
  tecladoAntes = teclado;
  if (fechou && document.activeElement === $('teclado') && entrada.toque) return $('teclado').blur();
  $('dock').style.bottom = teclado + 'px';
  // No PC os atalhos flutuam sobre a imagem. O teclado a encolhe: a linha do terminal fica
  // embaixo, e digitar sem ver o texto nao serve.
  entrada.altura = innerHeight - teclado - (entrada.toque || modoDock === 'tela' ? $('dock').offsetHeight : 0);
  $('medidor').style.bottom = teclado + $('dock').offsetHeight + 3 + 'px';
  if (!$('hub').hidden) menu.assentar();
  entrada.arrumar();
}
addEventListener('resize', medir);
visualViewport.addEventListener('resize', medir);

// ---- paineis
function mostrar(nome) {
  document.querySelectorAll('.painel').forEach(p => { p.hidden = p.id !== nome || !p.hidden; });
  if (!nome || $(nome).hidden) return entrada.focar();
  if (nome === 'terminal') terminal.abrir();
  if (nome === 'arquivos') arquivos.abrir();
  if (nome === 'opcoes') listarDispositivos();
}
document.querySelectorAll('[data-painel]').forEach(b => { b.onclick = () => mostrar(b.dataset.painel); });
document.querySelectorAll('[data-fechar]').forEach(b => { b.onclick = () => mostrar(null); });
$('novo-terminal').onclick = $('shell').onchange = () => { terminal.fechar(); terminal.abrir(); };
$('enviar').onclick = () => $('escolher').click();
$('escolher').onchange = e => { arquivos.enviar(e.target.files).then(() => { e.target.value = ''; }); };
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); if (token && e.dataTransfer.files.length) arquivos.enviar(e.dataTransfer.files); });
$('lista-atalhos').replaceChildren(...Object.entries(ATALHOS).flatMap(([grupo, lista]) => {
  const h = document.createElement('h3'), g = document.createElement('div');
  h.textContent = grupo;
  g.className = 'grade';
  g.append(...lista.map(([combo, faz, ...teclas]) => {
    const b = document.createElement('button'), s = document.createElement('small');
    b.className = 'tecla';
    s.textContent = faz;
    b.append(combo, s);
    b.onclick = async () => {
      navigator.vibrate?.(8);
      if (combo === 'Ctrl V') await mandarClip();
      enviar(['atalho', teclas]);
    };
    return b;
  }));
  return [h, g];
}));

// ---- opcoes
$('perfil').onchange = e => { pref.perfil = e.target.value; guardar(); enviar(['perfil', pref.perfil]); };
$('zoom').onchange = e => { entrada.zoom = +e.target.value || e.target.value; entrada.arrumar(); };
$('veloz').value = pref.veloz;
$('veloz').oninput = e => { entrada.veloz = pref.veloz = +e.target.value; guardar(); };
$('som').onchange = e => { e.target.checked ? som.ligar().catch(() => avisar('Não foi possível tocar o som.')) : som.desligar(); };
$('sover').onchange = e => enviar(['soVer', e.target.checked]);
$('clip').checked = pref.clip;
$('clip').onchange = e => { pref.clip = e.target.checked; guardar(); };
$('fisico').checked = pref.fisico;
$('fisico').onchange = e => { pref.fisico = e.target.checked; guardar(); enviar(['fisico', pref.fisico]); };
$('jogo').onchange = e => {
  entrada.prender = e.target.checked;
  if (!entrada.prender) document.exitPointerLock();
  else { mostrar(null); avisar('Clique na tela para prender o mouse. Esc solta; em tela cheia, segure Esc.'); }
};

const baixar = (blob, nome) => {
  if (nativo) {
    const l = new FileReader();
    l.onload = () => avisar(nativo.salvar(nome, blob.type, l.result.split(',')[1]) ? 'Salvo na pasta Downloads.' : 'Não foi possível salvar.');
    l.readAsDataURL(blob);
    return;
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = nome;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
};
const carimbo = () => new Date().toLocaleString('sv').replace(/[ :]/g, '-');
$('foto').onclick = () => $('tela').toBlob(b => baixar(b, `tela-${carimbo()}.png`));
$('gravar').onclick = () => {
  if (gravador) return gravador.stop();
  const partes = [];
  gravador = new MediaRecorder($('tela').captureStream(30), { mimeType: 'video/webm' });
  gravador.ondataavailable = e => partes.push(e.data);
  gravador.onstop = () => { baixar(new Blob(partes, { type: 'video/webm' }), `gravacao-${carimbo()}.webm`); gravador = null; pintar(); };
  const pintar = () => { $('gravar').setAttribute('aria-pressed', !!gravador); $('gravar').textContent = gravador ? 'Parar gravação' : 'Gravar vídeo'; };
  gravador.start(1000);
  pintar();
};

function listarDispositivos() {
  const tem = q => matchMedia(q).matches;
  const achados = [tem('(any-pointer: fine)') && 'mouse ou touchpad', tem('(any-pointer: coarse)') && 'tela de toque',
    teclouAqui && 'teclado'].filter(Boolean);
  $('dispositivos').textContent = 'Em uso neste aparelho: ' + (achados.join(', ') || 'nenhum detectado ainda');
}
let teclouAqui = false;
addEventListener('keydown', e => { if (e.code && e.keyCode !== 229) teclouAqui = true; }, true);
// Mouse ligado num celular ou toque num notebook: vale o que a pessoa acabou de usar.
addEventListener('pointerdown', e => {
  const toque = e.pointerType === 'touch';
  if (toque !== entrada.toque) { 
    document.body.classList.toggle('toque', toque);
    // No PC o campo vive focado; herdar esse foco faria o botao Teclado fechar em vez de abrir.
    if (toque) $('teclado').blur();
    medir();
  }
}, true);

// ---- ciclo de vida
document.addEventListener('visibilitychange', () => {
  if (!token) return;
  enviar(['pausa', document.hidden]); // escondido, nao gasta rede nem bateria
  if (!document.hidden) { video.esperando = true; navigator.wakeLock?.request('screen').then(w => { trava = w; }, () => {}); }
});
addEventListener('beforeunload', e => { if (token) e.preventDefault(); }); // Ctrl+W vai fechar esta aba, nao a do PC
setInterval(() => enviar(['ping', performance.now() * 1000]), 1000);
setInterval(() => {
  if (!estado) return;
  const ms = video.atraso === null ? null : Math.max(0, Math.round(video.atraso));
  $('medidor').textContent = ms === null ? '' : `${String(Math.min(ms, 9999)).padStart(4)} ms ${String(video.quadros).padStart(3)} fps`;
  $('conexao').textContent = `Atraso total: ${ms ?? '?'} ms. Rede: ${Math.round(rtt)} ms. Vídeo: ${(video.bytes * 8 / 1e6).toFixed(1)} de ${estado.mbps ?? '?'} Mbps (${estado.codec ?? ''}).`;
  video.quadros = video.bytes = 0;
}, 1000);
