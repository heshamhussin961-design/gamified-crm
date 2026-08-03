const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('alsaeb', {
  getConfig: () => ipcRenderer.invoke('get-config'),
  saveServerUrl: (url) => ipcRenderer.invoke('save-server-url', url),
  openRoute: (route) => ipcRenderer.invoke('open-route', route),
  // زرار «الرئيسية» جوّه صفحة النظام بينده دي.
  // من غيرها كان بيروح `/` — واللي بقى بيحوّل على `/admin`،
  // يعني الزرار بيرجّعك لنفس مكانك.
  goLauncher: () => ipcRenderer.invoke('go-launcher')
});
