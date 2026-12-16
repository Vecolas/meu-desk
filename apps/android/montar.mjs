// Monta o MeuDesk.apk sem Gradle: o app nao tem dependencias, entao bastam o JDK e
// as ferramentas oficiais do Android, baixadas uma vez em .ferramentas/ e conferidas
// por checksum. Baixa-las implica aceitar a licenca do Android SDK do Google.
//
// A chave de assinatura fica em %LOCALAPPDATA%\MeuDesk. Sem ela o Android recusa
// atualizar o app por cima: e preciso desinstalar antes.
import { execFileSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const aqui = path.dirname(fileURLToPath(import.meta.url)), raiz = path.join(aqui, '..', '..');
const cofre = path.join(raiz, '.ferramentas'), obra = path.join(aqui, 'saida', 'obra'), saida = path.join(aqui, 'saida', 'MeuDesk.apk');
const VERSAO = { codigo: '2', nome: '1.1.0' };
const GOOGLE = 'https://dl.google.com/android/repository/';
const PACOTES = {
  jdk: ['https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip',
    'sha256', 'bbebea1469996b276683c9299c227b294f85c847039c82633218186a4ad4fbf2'],
  plataforma: [GOOGLE + 'platform-36_r02.zip', 'sha1', '2c1a80dd4d9f7d0e6dd336ec603d9b5c55a6f576'],
  ferramentas: [GOOGLE + 'build-tools_r36.1_windows.zip', 'sha1', '95f048ae758dad90617975fe3f787f038b03338c'],
};

async function obter(nome) {
  const [url, tipo, certo] = PACOTES[nome], pasta = path.join(cofre, nome);
  if (!fs.existsSync(pasta)) {
    console.log('baixando', nome);
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${nome}: HTTP ${r.status}`);
    const dados = Buffer.from(await r.arrayBuffer());
    const soma = createHash(tipo).update(dados).digest('hex');
    if (soma !== certo) throw new Error(`${nome}: checksum ${soma} nao confere`);
    fs.mkdirSync(cofre, { recursive: true });
    const zip = pasta + '.zip', temp = pasta + '.tmp';
    fs.writeFileSync(zip, dados);
    fs.mkdirSync(temp, { recursive: true });
    execFileSync(path.join(process.env.SystemRoot, 'System32', 'tar.exe'), ['-xf', zip, '-C', temp]);
    fs.renameSync(temp, pasta);
    fs.unlinkSync(zip);
  }
  return path.join(pasta, fs.readdirSync(pasta)[0]); // todo pacote tem uma unica pasta dentro
}

const jdk = await obter('jdk'), plataforma = await obter('plataforma'), bt = await obter('ferramentas');
const java = path.join(jdk, 'bin', 'java.exe'), androidJar = path.join(plataforma, 'android.jar');
const rodar = (prog, args, op = {}) => execFileSync(prog, args, { stdio: 'inherit', ...op });

fs.rmSync(path.join(aqui, 'saida'), { recursive: true, force: true });
for (const d of ['res/values', 'res/mipmap-xxhdpi', 'gen', 'classes', 'dex']) fs.mkdirSync(path.join(obra, d), { recursive: true });
// Sem o arquivo, o app sai generico e pede o endereco na primeira abertura.
const fabrica = path.join(aqui, '..', 'endereco.json');
const endereco = fs.existsSync(fabrica) ? JSON.parse(fs.readFileSync(fabrica, 'utf8')).endereco : '';
if (endereco && !/^https:\/\/[\w.:-]+$/.test(endereco)) throw new Error('apps/endereco.json precisa de um endereco https simples');
fs.writeFileSync(path.join(obra, 'res/values/textos.xml'),
  `<?xml version="1.0" encoding="utf-8"?><resources><string name="app">Meu Desk</string><string name="endereco" translatable="false">${endereco}</string></resources>`);
// Cores da tela inicial: as mesmas do tema escuro do cliente web, lidas da folha dele.
const folha = fs.readFileSync(path.join(raiz, 'web', 'sistema.css'), 'utf8'), escuro = folha.slice(folha.indexOf('[data-tema="escuro"] {'));
const cores = ['fundo', 'sup-1', 'linha', 'texto', 'texto-fraco', 'acao', 'destaque'].map(n => {
  const cor = escuro.match(new RegExp(`--${n}: (#[0-9a-f]{6});`))?.[1];
  if (!cor) throw new Error('web/sistema.css sem o token --' + n + ' no tema escuro');
  return `<color name="${n.replace('-', '_')}">${cor}</color>`;
});
fs.writeFileSync(path.join(obra, 'res/values/cores.xml'), `<?xml version="1.0" encoding="utf-8"?><resources>${cores.join('')}</resources>`);
fs.copyFileSync(path.join(raiz, 'web', 'icone-512.png'), path.join(obra, 'res/mipmap-xxhdpi/icone_frente.png'));
// Icone adaptativo: sem ele o Android encolhe a imagem dentro de um circulo branco.
fs.mkdirSync(path.join(obra, 'res/mipmap-anydpi-v26'), { recursive: true });
fs.writeFileSync(path.join(obra, 'res/mipmap-anydpi-v26/icone.xml'), `<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/sup_1"/>
<foreground><inset android:drawable="@mipmap/icone_frente" android:inset="17%"/></foreground></adaptive-icon>`);

const bruto = path.join(obra, 'bruto.apk'), recursos = path.join(obra, 'res.zip');
rodar(path.join(bt, 'aapt2.exe'), ['compile', '--dir', path.join(obra, 'res'), '-o', recursos]);
rodar(path.join(bt, 'aapt2.exe'), ['link', '-o', bruto, '-I', androidJar, '--manifest', path.join(aqui, 'AndroidManifest.xml'),
  '--java', path.join(obra, 'gen'), '--min-sdk-version', '30', '--target-sdk-version', '36',
  '--version-code', VERSAO.codigo, '--version-name', VERSAO.nome, recursos]);
rodar(path.join(jdk, 'bin', 'javac.exe'), ['-encoding', 'UTF-8', '--release', '17', '-Xlint:-options', '-cp', androidJar, '-d', path.join(obra, 'classes'),
  path.join(obra, 'gen/pessoal/meudesk/R.java'), path.join(aqui, 'src/pessoal/meudesk/Principal.java')]);
const classes = fs.readdirSync(path.join(obra, 'classes/pessoal/meudesk')).map(f => path.join(obra, 'classes/pessoal/meudesk', f));
rodar(java, ['-cp', path.join(bt, 'lib', 'd8.jar'), 'com.android.tools.r8.D8', '--release', '--min-api', '30', '--lib', androidJar,
  '--output', path.join(obra, 'dex'), ...classes]);
rodar(path.join(bt, 'aapt.exe'), ['add', bruto, 'classes.dex'], { cwd: path.join(obra, 'dex') });
const alinhado = path.join(obra, 'alinhado.apk');
rodar(path.join(bt, 'zipalign.exe'), ['-f', '4', bruto, alinhado]);

const dados = path.join(process.env.LOCALAPPDATA, 'MeuDesk'), chave = path.join(dados, 'android.p12'), senha = path.join(dados, 'android.senha');
if (!fs.existsSync(chave)) {
  fs.mkdirSync(dados, { recursive: true });
  fs.writeFileSync(senha, randomBytes(24).toString('hex'));
  rodar(path.join(jdk, 'bin', 'keytool.exe'), ['-genkeypair', '-keystore', chave, '-storetype', 'PKCS12', '-storepass:file', senha,
    '-alias', 'meudesk', '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10950', '-dname', 'CN=Meu Desk']);
}
const assinador = ['-jar', path.join(bt, 'lib', 'apksigner.jar')];
rodar(java, [...assinador, 'sign', '--ks', chave, '--ks-pass', 'file:' + senha, '--out', saida, alinhado]);
rodar(java, [...assinador, 'verify', '--print-certs', saida]);
rodar(path.join(bt, 'aapt2.exe'), ['dump', 'badging', saida]);
console.log('\npronto:', saida, fs.statSync(saida).size, 'bytes');
