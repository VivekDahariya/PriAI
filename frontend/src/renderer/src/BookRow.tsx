import type { AIFile } from '../../shared/types'
import { toBooks } from './books'

/** More books than this do not fit on a shelf with readable titles. */
const MOST_BOOKS = 6

type Props = {
  aiName: string
  files: AIFile[]
  /** How much of each file is learned, from 0 to 1. Left out: all of it. */
  done?: number[]
  /** The big shelf of the build screen. */
  large?: boolean
}

/** Books standing in a shelf. Fills the height it gets. */
export function BookRow({ aiName, files, done, large = false }: Props) {
  // While building, the shelf moves along so the current book is always on it.
  const current = done ? Math.max(0, done.findIndex((part) => part < 1)) : 0
  const room = files.length > MOST_BOOKS ? MOST_BOOKS - 1 : MOST_BOOKS
  const first = Math.min(Math.max(0, current - room + 1), Math.max(0, files.length - room))
  const books = toBooks(aiName, files)
  const hidden = files.length - Math.min(files.length, room)
  const font = large ? 'text-2xl' : 'text-[17px]'

  return (
    <div className={`flex h-full items-end ${large ? 'gap-1.5 px-7' : 'gap-[3px] px-5'}`}>
      {books.slice(first, first + room).map((book, i) => {
        const part = done?.[first + i] ?? 1
        // Where there is room, the last book leans on the one before.
        const isLeaning = !done && books.length > 1 && books.length < 4 && i === books.length - 1
        const title = (
          <span className="mt-1.5 mb-1.5 flex min-h-0 flex-1 items-center border-t-2 border-b-2 border-current/45 pt-1.5 pb-1 [writing-mode:vertical-rl]">
            <span className="min-h-0 truncate">{book.title}</span>
          </span>
        )
        const spine = `absolute inset-0 flex rounded-t-[4px] px-1 leading-none font-semibold ${font}`

        return (
          <div
            key={first + i}
            title={files[first + i].name}
            style={{
              flex: `${book.thickness} 1 0`,
              maxWidth: large ? 60 + book.thickness * 45 : 42 + book.thickness * 24,
              height: `${book.height * 100}%`
            }}
            className={`relative min-w-0 ${isLeaning ? 'origin-bottom-left translate-x-4.5 -rotate-7' : ''}`}
          >
            {part < 1 && (
              <div
                style={part > 0 ? { borderColor: book.color } : undefined}
                className={`border-2 border-b-0 text-white/75 ${spine} ${part > 0 ? 'bg-white/8' : 'border-dashed border-white/40'}`}
              >
                {title}
              </div>
            )}
            {part > 0 && (
              <div
                aria-hidden={part < 1}
                style={{
                  backgroundColor: book.color,
                  color: book.textColor,
                  clipPath: part < 1 ? `inset(${(1 - part) * 100}% 0 0 0)` : undefined
                }}
                className={`spine border-2 border-b-0 border-transparent bg-origin-border motion-safe:transition-[clip-path] motion-safe:duration-500 ${spine}`}
              >
                {title}
              </div>
            )}
          </div>
        )
      })}
      {hidden > 0 && (
        <div
          className={`flex h-3/4 items-center rounded-t-[4px] border-2 border-b-0 border-white/40 px-1 leading-none font-semibold text-white/85 ${font}`}
        >
          <span className="[writing-mode:vertical-rl]">{hidden} more</span>
        </div>
      )}
    </div>
  )
}

/** The same books without titles, where there is little room. */
export function MiniBooks({ aiName, files, small = false }: { aiName: string; files: AIFile[]; small?: boolean }) {
  return (
    <div
      aria-hidden="true"
      className={`flex flex-none items-end gap-0.5 ${small ? 'h-9.5 w-13' : 'h-16'}`}
    >
      {toBooks(aiName, files)
        .slice(0, 5)
        .map((book, i) => (
          <div
            key={i}
            style={{
              backgroundColor: book.color,
              height: `${book.height * 100}%`,
              width: book.thickness * (small ? 6.5 : 13)
            }}
            className="spine rounded-t-[3px]"
          />
        ))}
    </div>
  )
}
