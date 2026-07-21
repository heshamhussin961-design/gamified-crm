const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('alsaeb', {
  getConfig: () => ipcRenderer.invoke('get-config'),
  saveServerUrl: (url) => ipcRenderer.invoke('save-server-url', url),
  openRoute: (route) => ipcRenderer.invoke('open-route', route)
});
