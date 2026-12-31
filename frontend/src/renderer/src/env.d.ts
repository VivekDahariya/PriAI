import type { PriAI } from '../../shared/types'

declare global {
  interface Window {
    priai: PriAI
  }
}
