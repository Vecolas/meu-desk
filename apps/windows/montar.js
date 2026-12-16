// Monta o instalador: baixa o Tailscale oficial, confere a assinatura digital e empacota.
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const aqui = __dirname, msi = path.join(aqui, 'recursos', 'tailscale.msi');

async function main() {
  // O visual tem uma fonte so: a tela inicial usa a mesma folha e a mesma letra do cliente web.
  const web = path.join(aqui, '..', '..', 'web');
  fs.copyFileSync(path.join(web, 'sistema.css'), path.join(aqui, 'sistema.css'));
  fs.cpSync(path.join(web, 'fontes'), path.join(aqui, 'fontes'), { recursive: true });
  // Sem o arquivo, o app sai generico e pede o endereco na primeira abertura.
  const fabrica = path.join(aqui, '..', 'endereco.json');
  const dados = fs.existsSync(fabrica) ? fs.readFileSync(fabrica, 'utf8') : '{ "endereco": "" }';
  fs.writeFileSync(path.join(aqui, 'endereco.json'), dados);
  fs.copyFileSync(path.join(web, 'icone-512.png'), path.join(aqui, 'recursos', 'icone.png'));
  if (process.argv.includes('--so-copiar')) return;
  const base = 'https://pkgs.tailscale.com/stable/';
  const nome = (await (await fetch(base + '?mode=json')).json()).MSIs.amd64;
  const marca = msi + '.versao';
  if (!fs.existsSync(msi) || !fs.existsSync(marca) || fs.readFileSync(marca, 'utf8') !== nome) {
    console.log('baixando', nome);
    const r = await fetch(base + nome);
    if (!r.ok) throw new Error('download do Tailscale falhou: ' + r.status);
    fs.writeFileSync(msi, Buffer.from(await r.arrayBuffer()));
    fs.writeFileSync(marca, nome);
  }
  const ps = `$s = Get-AuthenticodeSignature -LiteralPath '${msi.replace(/'/g, "''")}'; "$($s.Status)|$($s.SignerCertificate.Subject)"`;
  const assinatura = execFileSync('powershell', ['-NoProfile', '-Command', ps], { encoding: 'utf8' }).trim();
  console.log('assinatura:', assinatura);
  if (!/^Valid\|.*O="?Tailscale Inc/i.test(assinatura)) throw new Error('o instalador do Tailscale nao tem a assinatura esperada');
  await require('electron-builder').build({ publish: 'never' });
}
main().catch(e => { console.error(e); process.exit(1); });
