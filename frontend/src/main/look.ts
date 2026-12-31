import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { app } from 'electron'
import type { Look } from '../shared/types'

const LOOKS: Look[] = ['system', 'light', 'dark']

// Kept here and not in the backend, because the window opens before the
// backend is there.
const file = () => join(app.getPath('userData'), 'look.json')

export function readLook(): Look {
  try {
    const { look } = JSON.parse(readFileSync(file(), 'utf8'))
    return LOOKS.includes(look) ? look : 'system'
  } catch {
    // Nothing chosen yet.
    return 'system'
  }
}

export function saveLook(look: Look): void {
  mkdirSync(dirname(file()), { recursive: true })
  writeFileSync(file(), JSON.stringify({ look }))
}
