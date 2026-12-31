import type { AIFile } from '../../shared/types'
import { withoutType } from './text'

export type Book = {
  title: string
  color: string
  textColor: string
  /** Compared with the other books. */
  thickness: number
  /** A part of the shelf's height. */
  height: number
}

const BOOKS = 5

/** Yellow is the only light one. */
const YELLOW = 3

const SMALLEST = 10_000
const BIGGEST = 50_000_000

function numberFrom(text: string): number {
  let number = 0
  for (const letter of text) number = (number * 31 + letter.codePointAt(0)!) % 997
  return number
}

/**
 * Bigger files are thicker books. The look comes only from the names, so an AI
 * looks the same on every screen. Neighbours never share a color.
 */
export function toBooks(aiName: string, files: AIFile[]): Book[] {
  const firstColor = numberFrom(aiName.trim().replace(/\s+/g, ' '))

  return files.map((file, position) => {
    const color = ((firstColor + position) % BOOKS) + 1
    const size = Math.min(Math.max(file.size ?? SMALLEST, SMALLEST), BIGGEST)
    const thickness = Math.log(size / SMALLEST) / Math.log(BIGGEST / SMALLEST)

    return {
      title: withoutType(file.name),
      color: `var(--color-book-${color})`,
      textColor: color === YELLOW ? '#17223b' : '#ffffff',
      thickness: 1 + thickness,
      height: 0.82 + (numberFrom(file.name) % 9) * 0.015
    }
  })
}
