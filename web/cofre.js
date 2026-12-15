// Senha lembrada, so no celular e so se a pessoa marcar.
// Decisao: fica cifrada com uma chave que o navegador guarda e nao entrega (nao extraivel),
// entao a senha nao aparece em texto no armazenamento do app. Isso NAO protege contra quem
// pega o celular desbloqueado: essa pessoa abre o app e conecta.
const abrir = () => new Promise((ok, erro) => {
  const p = indexedDB.open('meudesk-cofre', 1);
  p.onupgradeneeded = () => p.result.createObjectStore('senha');
  p.onsuccess = () => ok(p.result);
  p.onerror = () => erro(p.error);
});

async function usar(modo, acao) {
  const db = await abrir();
  try {
    return await new Promise((ok, erro) => {
      const t = db.transaction('senha', modo), p = acao(t.objectStore('senha'));
      t.oncomplete = () => ok(p.result);
      t.onerror = t.onabort = () => erro(t.error);
    });
  } finally { db.close(); }
}

export async function lembrar(senha) {
  const chave = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const dado = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, chave, new TextEncoder().encode(senha));
  await usar('readwrite', s => s.put({ chave, iv, dado }, 'atual'));
}

export const esquecer = () => usar('readwrite', s => s.delete('atual'));

export async function lembrada() {
  const g = await usar('readonly', s => s.get('atual'));
  if (!g) return '';
  return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: g.iv }, g.chave, g.dado));
}
