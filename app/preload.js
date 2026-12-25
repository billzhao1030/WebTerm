'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('webtermApp', {
  platform: process.platform,
  fonts: () => ipcRenderer.invoke('fonts'),
  notify: (title, body) => ipcRenderer.invoke('notify', title, body),
  options: () => ipcRenderer.invoke('options'),
  setOption: (name, value) => ipcRenderer.invoke('option', name, value),
  changeServer: () => ipcRenderer.send('servers'),
});

// 这几个只有自带的连接页能用，main.js 会再查一遍是谁在叫
if (location.protocol === 'file:') {
  contextBridge.exposeInMainWorld('connection', {
    state: () => ipcRenderer.invoke('connect:state'),
    go: (address) => ipcRenderer.invoke('connect:go', address),
    trust: () => ipcRenderer.invoke('connect:trust'),
  });
}
