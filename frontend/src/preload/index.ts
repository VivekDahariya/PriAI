import { contextBridge, ipcRenderer, webUtils } from 'electron'
import type { AnswerEvent, PriAI } from '../shared/types'

let asked = 0

const priai: PriAI = {
  getModel: () => ipcRenderer.invoke('model:get'),
  getModelChoices: () => ipcRenderer.invoke('model:choices'),
  chooseModel: (name) => ipcRenderer.invoke('model:choose', name),
  downloadModel: (name) => ipcRenderer.invoke('model:download', name),
  stopDownload: () => ipcRenderer.invoke('model:stop'),
  getOllama: () => ipcRenderer.invoke('ollama:get'),
  getStorage: () => ipcRenderer.invoke('storage:get'),
  showStorage: () => ipcRenderer.invoke('storage:show'),
  getLook: () => ipcRenderer.invoke('look:get'),
  setLook: (look) => ipcRenderer.invoke('look:set', look),
  showSource: () => ipcRenderer.invoke('source:show'),
  getVersion: () => ipcRenderer.invoke('app:version'),
  listAIs: () => ipcRenderer.invoke('ais:list'),
  getAI: (id) => ipcRenderer.invoke('ai:get', id),
  changeDetails: (id, details) => ipcRenderer.invoke('ai:change', id, details),
  removeFile: (id, fileId) => ipcRenderer.invoke('ai:remove-file', id, fileId),
  deleteAI: (id) => ipcRenderer.invoke('ai:delete', id),
  addFiles: (id, paths) => ipcRenderer.invoke('build:add', id, paths),
  buildAgain: (id) => ipcRenderer.invoke('build:again', id),
  startBuild: (ai) => ipcRenderer.invoke('build:start', ai),
  getBuild: () => ipcRenderer.invoke('build:get'),
  stopBuild: () => ipcRenderer.invoke('build:stop'),
  prepareChat: () => ipcRenderer.invoke('chat:prepare'),
  getChat: (aiId) => ipcRenderer.invoke('chat:get', aiId),
  clearChat: (aiId) => ipcRenderer.invoke('chat:clear', aiId),
  saveAnswer: (aiId, askedAt, saved) => ipcRenderer.invoke('chat:save', aiId, askedAt, saved),
  getFigure: (aiId, figure) => ipcRenderer.invoke('chat:figure', aiId, figure),
  ask: (aiId, question, onEvent) =>
    new Promise((resolve) => {
      // Each question has its own channel, so late pieces of a stopped answer
      // never end up in the next one.
      const channel = `chat:event:${++asked}`

      ipcRenderer.on(channel, (_event, answerEvent: AnswerEvent | null) => {
        if (answerEvent) {
          onEvent(answerEvent)
          return
        }
        // The end comes through the same channel as the answer. Anything else
        // could overtake the last piece of it.
        ipcRenderer.removeAllListeners(channel)
        resolve()
      })
      ipcRenderer.send('chat:ask', channel, aiId, question)
    }),
  stopAnswer: () => ipcRenderer.invoke('chat:stop'),
  pathOf: (file) => webUtils.getPathForFile(file)
}

contextBridge.exposeInMainWorld('priai', priai)
