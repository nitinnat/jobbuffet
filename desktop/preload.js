// all the app's own page can ask of the shell: to show a role's application page and work on it
const { contextBridge, ipcRenderer } = require('electron')

const ask = (action) => (value) => ipcRenderer.invoke('apply', action, value)
contextBridge.exposeInMainWorld('applying', {
  open: ask('open'),
  place: ask('place'),
  fill: ask('fill'),
  clear: ask('clear'),
  focus: ask('focus'),
  look: ask('look'),
  back: ask('back'),
  reload: ask('reload'),
  external: ask('external'),
  close: ask('close'),
  watch(show) {
    const heard = (_, state) => show(state)
    ipcRenderer.on('applying', heard)
    return () => ipcRenderer.removeListener('applying', heard)
  },
})
