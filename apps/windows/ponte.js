// Liga a tela inicial ao processo principal. Na pagina remota nada e exposto.
const { contextBridge, ipcRenderer } = require('electron');
if (location.protocol === 'file:') contextBridge.exposeInMainWorld('app', {
  endereco: () => ipcRenderer.invoke('endereco'),
  conectar: t => ipcRenderer.invoke('conectar', t),
  tailscale: () => ipcRenderer.invoke('tailscale'),
});
