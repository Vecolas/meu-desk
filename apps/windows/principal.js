// App Windows: uma janela propria para o cliente servido pelo host.
// Decisao: a interface vem do PC controlado, e nao de uma copia aqui dentro; assim
// app e host nunca ficam em versoes diferentes. O conteudo remoto roda isolado,
// sem acesso ao Node, e so recebe as permissoes que o controle remoto usa.
const { app, BrowserWindow, Menu, ipcMain, net, session, shell } = require('electron');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

const PERMITIDAS = new Set(['clipboard-read', 'clipboard-sanitized-write', 'pointerLock', 'keyboardLock', 'fullscreen', 'screen-wake-lock']);
const INICIO = path.join(__dirname, 'inicio.html');
const TAILSCALE = path.join(process.env.ProgramFiles || 'C:\\Program Files', 'Tailscale', 'tailscale-ipn.exe');
const arquivo = () => path.join(app.getPath('userData'), 'endereco.json');
let janela = null, permitido = null;

function lerEndereco() {
  for (const f of [arquivo(), path.join(__dirname, 'endereco.json')]) {
    try { return JSON.parse(fs.readFileSync(f, 'utf8')).endereco; } catch { /* tenta o proximo */ }
  }
  return '';
}

function normalizar(texto) {
  let t = String(texto).trim();
  if (t && !/^https?:\/\//i.test(t)) t = 'https://' + t;
  try {
    const u = new URL(t);
    // Fora do proprio PC, sem HTTPS a senha iria aberta e o video nem funciona.
    return u.protocol === 'https:' || u.hostname === 'localhost' ? u.origin : null;
  } catch { return null; }
}

async function conectar(texto) {
  const origem = normalizar(texto);
  if (!origem) return { erro: 'Endereço inválido. Use o formato https://nome-do-pc.ts.net:8443.' };
  try {
    const r = await net.fetch(origem + '/manifest.webmanifest', { signal: AbortSignal.timeout(8000), cache: 'no-store' });
    if (!r.ok || (await r.json()).name !== 'Meu Desk') return { erro: 'Esse endereço respondeu, mas não é o Meu Desk.' };
  } catch {
    return { erro: 'O PC não respondeu.', tailscale: fs.existsSync(TAILSCALE) };
  }
  fs.writeFileSync(arquivo(), JSON.stringify({ endereco: origem }));
  permitido = origem;
  janela.loadURL(origem + '/').catch(() => {}); // a falha e tratada em did-fail-load
  return {};
}

// So a tela inicial local fala com este processo; a pagina remota nao.
const daTelaInicial = e => e.senderFrame?.url === pathToFileURL(INICIO).href;
ipcMain.handle('endereco', e => daTelaInicial(e) ? lerEndereco() : null);
ipcMain.handle('conectar', (e, t) => daTelaInicial(e) ? conectar(t) : null);
ipcMain.handle('tailscale', e => {
  if (!daTelaInicial(e)) return;
  if (fs.existsSync(TAILSCALE)) shell.openPath(TAILSCALE);
  else shell.openExternal('https://tailscale.com/download/windows');
});

function abrir() {
  janela = new BrowserWindow({
    width: 1280, height: 800, minWidth: 480, minHeight: 360, backgroundColor: '#1a1129', title: 'Meu Desk',
    webPreferences: { preload: path.join(__dirname, 'ponte.js'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  const w = janela.webContents;
  // A pagina pede confirmacao ao fechar por causa do navegador; aqui isso travaria o X da janela.
  w.on('will-prevent-unload', e => e.preventDefault());
  w.on('will-navigate', (e, url) => { if (!permitido || new URL(url).origin !== permitido) e.preventDefault(); });
  w.setWindowOpenHandler(() => ({ action: 'deny' }));
  w.on('did-fail-load', (_e, codigo, _d, _u, principal) => { if (principal && codigo !== -3) janela.loadFile(INICIO); });
  // O X encerra o processo na hora, sem depender da pagina. O acesso vive so na
  // memoria dela, entao reabrir sempre pede a senha.
  janela.on('close', () => { session.defaultSession.flushStorageData(); app.exit(0); });
  janela.loadFile(INICIO);
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => { if (janela) { if (janela.isMinimized()) janela.restore(); janela.focus(); } });
  app.whenReady().then(() => {
    // Sem menu, Alt, Ctrl+W e Ctrl+R vao para o PC remoto em vez de mexer nesta janela.
    Menu.setApplicationMenu(null);
    const pode = (origem, p) => {
      try { return permitido !== null && new URL(origem).origin === permitido && PERMITIDAS.has(p); } catch { return false; }
    };
    session.defaultSession.setPermissionRequestHandler((w, p, ok, d) => ok(pode(d.requestingUrl || w.getURL(), p)));
    session.defaultSession.setPermissionCheckHandler((_w, p, origem) => pode(origem, p));
    abrir();
  });
  app.on('window-all-closed', () => app.quit());
}
