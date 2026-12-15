// Tela inicial: tenta o ultimo endereco sozinha e, se falhar, diz o que fazer.
const $ = id => document.getElementById(id);

async function conectar() {
  $('c').disabled = true;
  $('t').hidden = true;
  $('m').textContent = 'Conectando…';
  const r = await window.app.conectar($('e').value);
  $('c').disabled = false;
  $('m').textContent = r.erro ?? '';
  if (!('tailscale' in r)) return;
  $('m').textContent += r.tailscale ? ' Confira se o Tailscale está conectado, na mesma conta, nos dois aparelhos.'
    : ' O Tailscale não está instalado nesta máquina.';
  $('t').textContent = r.tailscale ? 'Abrir o Tailscale' : 'Baixar o Tailscale';
  $('t').hidden = false;
}
document.forms[0].onsubmit = e => { e.preventDefault(); conectar(); };
$('t').onclick = () => window.app.tailscale();
window.app.endereco().then(e => { $('e').value = e; if (e) conectar(); });
