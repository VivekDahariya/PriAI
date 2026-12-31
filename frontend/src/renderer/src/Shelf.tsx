import type { ReactNode } from 'react'
import type { AI, Build } from '../../shared/types'
import { BookRow } from './BookRow'
import { count, day } from './text'
import { Button } from './ui'

/** One place in the bookcase: books on a board. It can fill all the height there is. */
export function Bay({ children, fills = false }: { children?: ReactNode; fills?: boolean }) {
  return (
    <span className={`flex w-full flex-col ${fills ? 'flex-1' : ''}`}>
      <span
        className={`bay relative block overflow-hidden transition-colors group-hover:bg-bay-over ${fills ? 'min-h-56 flex-1' : 'h-(--bay-height)'}`}
      >
        <span className="absolute inset-0 block">{children}</span>
      </span>
      <span className="board block h-3.5" />
    </span>
  )
}

function Plate({ name, children, hasButton = false }: { name: string; children: ReactNode; hasButton?: boolean }) {
  return (
    <span
      className={`plate mx-3 mt-3 flex min-h-17 flex-1 flex-col justify-center py-2 pl-4 ${hasButton ? 'pr-24' : 'pr-4'}`}
    >
      <span className="line-clamp-2 text-[21px] leading-tight font-bold wrap-anywhere">{name}</span>
      {children}
    </span>
  )
}

const WHOLE = 'group flex h-full w-full cursor-pointer flex-col text-left'

/** One AI on the home screen. */
export function Shelf({ ai, onOpen, onAsk }: { ai: AI; onOpen: () => void; onAsk: () => void }) {
  return (
    <div className="relative h-full">
      <button type="button" onClick={onOpen} className={WHOLE}>
        <Bay>
          <BookRow aiName={ai.name} files={ai.files ?? []} />
        </Bay>
        <Plate name={ai.name} hasButton={ai.files !== null}>
          {ai.files ? (
            <span className="text-base text-soft">
              {count(ai.files.length, 'file')},{' '}
              {ai.last_asked ? `last asked ${day(ai.last_asked)}` : `built ${day(ai.created_at)}`}
            </span>
          ) : (
            <span className="text-base text-warning">The saved data can't be read. Open it to delete it.</span>
          )}
        </Plate>
      </button>
      {ai.files && (
        <div className="absolute right-5.5 bottom-3.5">
          <Button kind="blue" size="small" aria-label={`Ask ${ai.name}`} onClick={onAsk}>
            Ask
          </Button>
        </div>
      )}
    </div>
  )
}

/** An AI that is being built, or whose result the user has not seen yet. */
export function BuildShelf({ build, onOpen }: { build: Build; onOpen: () => void }) {
  return (
    <button type="button" onClick={onOpen} className={WHOLE}>
      <Bay>
        <BookRow aiName={build.name} files={build.files} done={build.files.map((file) => file.done)} />
      </Bay>
      <Plate name={build.name}>
        <span
          className={`text-base font-semibold underline underline-offset-3 ${build.state === 'failed' ? 'text-warning' : 'text-blue'}`}
        >
          {buildLine(build)}
        </span>
      </Plate>
    </button>
  )
}

export function buildLine(build: Build): string {
  return {
    building: build.stopping ? 'Stopping…' : `Building, ${build.percent}%`,
    done: 'Ready. See how it went',
    failed: 'Could not be built. See why',
    stopped: 'Stopped'
  }[build.state]
}
