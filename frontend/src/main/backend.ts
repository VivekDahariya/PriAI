import { spawn, type ChildProcess } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { app } from 'electron'
import type { AnswerEvent, Result } from '../shared/types'

// The first time, macOS checks every part of a new app before it runs.
const START_SECONDS = 180

let child: ChildProcess | null = null
let address: Promise<string> | null = null

/** Starts the backend once and returns its address. */
function start(): Promise<string> {
  address ??= launch().catch((error) => {
    // Lets the next call try again.
    stopBackend()
    throw error
  })
  return address
}

type Places = {
  python: string
  /** Where the AIs are kept. */
  folder: string
  env: NodeJS.ProcessEnv
}

/** The finished app brings everything it needs. During development it uses the project folder. */
function places(): Places {
  if (!app.isPackaged) {
    const folder = join(app.getAppPath(), '..', 'backend')
    const program = process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']
    return { python: join(folder, 'venv', ...program), folder, env: {} }
  }

  const own = process.resourcesPath
  const folder = join(app.getPath('userData'), 'data')
  mkdirSync(folder, { recursive: true })

  return {
    python: join(own, 'python', 'bin', 'python3.13'),
    folder,
    env: {
      PYTHONPATH: join(own, 'backend'),
      // Settings of another Python on this computer.
      PYTHONHOME: undefined,
      PYTHONNOUSERSITE: '1',
      // An app that changes itself is no longer trusted by macOS.
      PYTHONDONTWRITEBYTECODE: '1',
      HF_HUB_CACHE: join(own, 'models'),
      HF_HUB_OFFLINE: '1',
      PRIAI_OLLAMA: join(own, 'ollama', 'ollama')
    }
  }
}

function launch(): Promise<string> {
  return new Promise((resolve, reject) => {
    const { python, folder, env } = places()

    if (!existsSync(python)) {
      reject(new Error(`Python was not found at ${python}.`))
      return
    }

    const backend = spawn(python, ['-m', 'app.desktop'], {
      cwd: folder,
      env: { ...process.env, ...env, PYTHONUTF8: '1', PYTHONUNBUFFERED: '1' }
    })
    child = backend

    let output = ''
    let lastError = ''

    const timer = setTimeout(
      () => reject(new Error(`It did not start within ${START_SECONDS} seconds.`)),
      START_SECONDS * 1000
    )

    backend.stdout.on('data', (data) => {
      process.stdout.write(data)
      output = (output + data).slice(-2000)
      const port = output.match(/PRIAI_PORT=(\d+)\s/)
      if (port) {
        clearTimeout(timer)
        resolve(`http://127.0.0.1:${port[1]}`)
      }
    })

    backend.stderr.on('data', (data) => {
      process.stderr.write(data)
      lastError = String(data).trim().split('\n').at(-1) || lastError
    })

    backend.on('error', (error) => {
      clearTimeout(timer)
      reject(error)
    })

    backend.on('exit', (code) => {
      clearTimeout(timer)
      if (child === backend) {
        child = null
        address = null
      }
      reject(new Error(lastError || `It stopped with code ${code}.`))
    })
  })
}

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'

type Options = {
  body?: unknown
  /** Without a method, a request with a body is a POST. */
  method?: Method
  signal?: AbortSignal
}

async function send(path: string, { body, method, signal }: Options): Promise<Response> {
  const response = await fetch((await start()) + path, {
    method: method ?? (body === undefined ? 'GET' : 'POST'),
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal
  })
  if (!response.ok) {
    const answer = await response.json().catch(() => null)
    const detail = typeof answer?.detail === 'string' ? answer.detail : null
    throw new Error(detail ?? `PriAI answered with error ${response.status}.`)
  }
  return response
}

function problemOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

export async function request<T>(path: string, body?: unknown, method?: Method): Promise<Result<T>> {
  try {
    return { ok: true, data: (await (await send(path, { body, method })).json()) as T }
  } catch (error) {
    return { ok: false, problem: problemOf(error) }
  }
}

/** Calls onEvent for every line of the answer, until it ends or is stopped. */
export async function requestEvents(
  path: string,
  body: unknown,
  signal: AbortSignal,
  onEvent: (event: AnswerEvent) => void
): Promise<void> {
  let ended = false

  try {
    const response = await send(path, { body, signal })
    let rest = ''

    for await (const text of response.body!.pipeThrough(new TextDecoderStream())) {
      const lines = (rest + text).split('\n')
      rest = lines.pop()!
      for (const line of lines) {
        const event = JSON.parse(line) as AnswerEvent
        ended ||= event.type === 'end' || event.type === 'error'
        onEvent(event)
      }
    }
    if (!ended) throw new Error('The answer was cut off. Ask again.')
  } catch (error) {
    if (!signal.aborted) onEvent({ type: 'error', problem: problemOf(error) })
  }
}

/** Closing its input tells the backend to finish its work and stop. */
export function stopBackend(): void {
  child?.stdin?.end()
  child = null
  address = null
}
