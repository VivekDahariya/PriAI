import { join } from 'node:path'
import { app, BrowserWindow, dialog, ipcMain, nativeTheme, shell } from 'electron'
import type {
  AI,
  AnswerEvent,
  Build,
  Details,
  Figure,
  Look,
  Model,
  ModelChoice,
  NewAI,
  Result,
  Storage,
  Turn
} from '../shared/types'
import { request, requestEvents, stopBackend } from './backend'
import { readLook, saveLook } from './look'

/** The build that is running, so closing the window can warn about it. */
let building: Build | null = null

function openWindow(): void {
  const window = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 480,
    minHeight: 560,
    show: false,
    title: 'PriAI',
    // The color of the first moment, before the screen is there.
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#131B2E' : '#F3F5F9',
    webPreferences: { preload: join(import.meta.dirname, '../preload/index.cjs') }
  })

  window.once('ready-to-show', () => window.show())

  window.on('close', (event) => {
    if (!building) return
    const choice = dialog.showMessageBoxSync(window, {
      type: 'question',
      message: `${building.name} is still being built`,
      detail: 'If you quit now, the build stops and you have to start it again.',
      buttons: ['Keep building', 'Quit'],
      defaultId: 0,
      cancelId: 0
    })
    if (choice === 0) event.preventDefault()
  })

  // PriAI only ever shows its own screens.
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (event) => event.preventDefault())

  const devServer = process.env['ELECTRON_RENDERER_URL']
  if (!app.isPackaged && devServer) {
    window.loadURL(devServer)
  } else {
    window.loadFile(join(import.meta.dirname, '../renderer/index.html'))
  }
}

ipcMain.handle('ais:list', async () => {
  const result = await request<AI[]>('/ais')
  console.log(result.ok ? `HOME SCREEN: ${result.data.length} AIs` : `HOME SCREEN PROBLEM: ${result.problem}`)
  return result
})

function remember<T extends Build | null>(result: Result<T>): Result<T> {
  const build = result.ok ? result.data : null
  if (building && build && build.state !== 'building') {
    console.log(`BUILD ${build.state.toUpperCase()}: ${build.name}, ${build.seconds} seconds`)
  }
  building = build?.state === 'building' ? build : null
  return result
}

ipcMain.handle('build:start', async (_event, ai: NewAI) => remember(await request<Build>('/builds', ai)))
ipcMain.handle('build:get', async () => remember(await request<Build | null>('/builds/current')))
ipcMain.handle('build:stop', async () => remember(await request<Build | null>('/builds/current/stop', {})))

const pathOf = (aiId: string) => `/ais/${encodeURIComponent(aiId)}`

ipcMain.handle('build:add', async (_event, id: string, paths: string[]) =>
  remember(await request<Build>(`${pathOf(id)}/files`, { paths }))
)
ipcMain.handle('build:again', async (_event, id: string) =>
  remember(await request<Build>(`${pathOf(id)}/build`, {}))
)

/** Shows in the terminal what was changed, or why it was not. */
function report<T>(done: string, result: Result<T>): Result<T> {
  console.log(result.ok ? done : `${done} DID NOT WORK: ${result.problem}`)
  return result
}

ipcMain.handle('ai:get', (_event, id: string) => request<AI>(pathOf(id)))
ipcMain.handle('ai:change', async (_event, id: string, details: Details) =>
  report('SAVE DETAILS', await request<AI>(pathOf(id), details, 'PATCH'))
)
ipcMain.handle('ai:remove-file', async (_event, id: string, fileId: string) =>
  report('REMOVE FILE', await request<AI>(`${pathOf(id)}/files/remove`, { id: fileId }))
)
ipcMain.handle('ai:delete', async (_event, id: string) =>
  report('DELETE AI', await request(pathOf(id), undefined, 'DELETE'))
)

ipcMain.handle('model:get', () => request<Model>('/model'))
ipcMain.handle('model:choices', () => request<ModelChoice[]>('/model/choices'))
ipcMain.handle('model:choose', async (_event, name: string) =>
  report(`USE MODEL ${name}`, await request<Model>('/model/choose', { name }))
)
ipcMain.handle('model:download', async (_event, name: string) =>
  report(`DOWNLOAD MODEL ${name}`, await request<Model>('/model/download', { name }))
)
ipcMain.handle('model:stop', () => request<Model>('/model/download/stop', {}))
ipcMain.handle('ollama:get', () => shell.openExternal('https://ollama.com/download'))

ipcMain.handle('source:show', () => shell.openExternal('https://github.com/VivekDahariya/PriAI'))

ipcMain.handle('storage:get', () => request<Storage>('/storage'))
ipcMain.handle('storage:show', async () => {
  const result = await request<Storage>('/storage')
  if (result.ok) await shell.openPath(result.data.folder)
})

ipcMain.handle('look:get', () => nativeTheme.themeSource)
ipcMain.handle('look:set', (_event, look: Look) => {
  nativeTheme.themeSource = look
  saveLook(look)
})

ipcMain.handle('app:version', () => app.getVersion())

const chatOf = (aiId: string) => `${pathOf(aiId)}/chat`

ipcMain.handle('chat:prepare', () => request('/chat/prepare', {}))
ipcMain.handle('chat:get', (_event, aiId: string) => request<Turn[]>(chatOf(aiId)))
ipcMain.handle('chat:clear', (_event, aiId: string) => request<Turn[]>(`${chatOf(aiId)}/clear`, {}))

ipcMain.handle('chat:save', (_event, aiId: string, askedAt: string, saved: boolean) =>
  request<Turn[]>(`${chatOf(aiId)}/save`, { asked_at: askedAt, saved })
)
ipcMain.handle('chat:figure', (_event, aiId: string, { id, page, box }: Figure) =>
  request<string>(`${pathOf(aiId)}/figure`, { id, page, box })
)

let answering: AbortController | null = null

ipcMain.on('chat:ask', async (event, channel: string, aiId: string, question: string) => {
  const tell = (answerEvent: AnswerEvent | null) => {
    if (!event.sender.isDestroyed()) event.sender.send(channel, answerEvent)
  }

  answering?.abort()
  const mine = (answering = new AbortController())
  const started = Date.now()

  await requestEvents('/chat/stream', { ai_id: aiId, question }, mine.signal, (answerEvent: AnswerEvent) => {
    if (answerEvent.type === 'answer') {
      const seconds = ((Date.now() - started) / 1000).toFixed(1)
      console.log(`ANSWER: ${answerEvent.turn.match} match, ${seconds} seconds`)
    }
    if (answerEvent.type === 'error') console.log(`ANSWER PROBLEM: ${answerEvent.problem}`)
    tell(answerEvent)
  })

  if (answering === mine) answering = null
  tell(null)
})

ipcMain.handle('chat:stop', () => answering?.abort())

app.whenReady().then(() => {
  nativeTheme.themeSource = readLook()
  openWindow()
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) openWindow()
  })
})

app.on('window-all-closed', () => {
  // On a Mac, apps stay open without a window. While PriAI is started from
  // the terminal, closing the window should end it.
  if (process.platform !== 'darwin' || !app.isPackaged) app.quit()
})

app.on('will-quit', stopBackend)
