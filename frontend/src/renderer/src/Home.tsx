import { useEffect, useState } from 'react'
import type { AI, Build, Result } from '../../shared/types'
import { ModelPanel } from './ModelPanel'
import { Bay, BuildShelf, Shelf } from './Shelf'
import { Button } from './ui'
import type { ModelState } from './useModel'

type Props = {
  /** Null until they are loaded. */
  result: Result<AI[]> | null
  /** Those that are shown, without the one that is being built. */
  ais: AI[]
  build: Build | null
  model: ModelState
  onRetry: () => void
  onOpenBuild: () => void
  onOpen: (ai: AI) => void
  onAsk: (ai: AI) => void
  onNew: () => void
  onSettings: () => void
}

export function Home(props: Props) {
  const { result, ais, build, model, onRetry, onOpenBuild, onOpen, onAsk, onNew, onSettings } = props
  const { columns, rows, bayHeight } = useBookcase()

  const isEmpty = result?.ok && ais.length === 0 && !build
  const needsModel = result?.ok && model.model !== null && !model.model.installed
  const isBuilding = build?.state === 'building'

  // Free places, so the bookcase always reaches the end of the window.
  const used = ais.length + (build ? 1 : 0) + (isBuilding ? 0 : 1)
  const places = Math.max(Math.ceil(used / columns), rows) * columns

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-5 px-12 py-5">
        <div className="flex flex-col gap-1.5">
          <div className="text-2xl leading-tight font-bold">PriAI</div>
          <h1 className="text-[50px] leading-none font-bold tracking-[-0.025em]">Teach once. Ask forever.</h1>
          {isEmpty && (
            <p className="mt-2 max-w-[60ch] text-[19px] text-soft">
              Give PriAI your books, notes and sheets. It becomes an AI that answers only from them, on this Mac.
            </p>
          )}
        </div>
        <div className="flex gap-4">
          <Button size="large" onClick={onSettings}>
            Settings
          </Button>
          {result?.ok && !isEmpty && !isBuilding && (
            <Button kind="blue" size="large" onClick={onNew}>
              Build new AI
            </Button>
          )}
        </div>
      </header>

      <main className="flex flex-1 flex-col gap-6 border-t-16 border-lip bg-wall px-8.5 pt-5.5 pb-7 shadow-[inset_0_14px_16px_-10px_rgb(0_0_0/0.55)]">
        {result === null && (
          <p role="status" className="text-[19px] text-white">
            Opening your AIs…
          </p>
        )}
        {result?.ok === false && <Problem text={result.problem} onRetry={onRetry} />}
        {needsModel && <ModelPanel state={model} />}
        {result?.ok && (
          <ul
            style={{
              gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
              ['--bay-height' as string]: `${bayHeight}px`
            }}
            className="grid gap-x-5.5 gap-y-6"
          >
            {build && (
              <li>
                <BuildShelf build={build} onOpen={onOpenBuild} />
              </li>
            )}
            {ais.map((ai) => (
              <li key={ai.id}>
                <Shelf ai={ai} onOpen={() => onOpen(ai)} onAsk={() => onAsk(ai)} />
              </li>
            ))}
            {!isBuilding && (
              <li>
                <Bay>
                  <span className="flex h-full flex-col items-center justify-center gap-4 px-4 text-center">
                    <span className="text-xl font-semibold text-white">
                      {isEmpty ? 'Your bookcase is empty' : 'This shelf is free'}
                    </span>
                    <Button kind="yellow" size="large" onClick={onNew}>
                      {isEmpty ? 'Build your first AI' : 'Build new AI'}
                    </Button>
                  </span>
                </Bay>
              </li>
            )}
            {Array.from({ length: places - used }, (_, i) => (
              <li key={`free ${i}`} aria-hidden="true">
                <Bay />
              </li>
            ))}
          </ul>
        )}
      </main>
    </div>
  )
}

/** Above and below the bookcase. */
const AROUND = 168

/** Of a place without its bay: the board, the name and the gap to the next. */
const UNDER_BAY = 118

const LOWEST_BAY = 180
const HIGHEST_BAY = 320

/** How many places the window has room for, and how high they can be. */
function useBookcase() {
  const measure = () => {
    const room = window.innerHeight - AROUND
    const rows = Math.max(1, Math.floor(room / (LOWEST_BAY + UNDER_BAY)))
    return {
      columns: Math.max(1, Math.floor((window.innerWidth - 46) / 342)),
      rows,
      bayHeight: Math.min(HIGHEST_BAY, Math.max(LOWEST_BAY, Math.floor(room / rows) - UNDER_BAY))
    }
  }
  const [size, setSize] = useState(measure)

  useEffect(() => {
    const update = () => setSize(measure())
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [])

  return size
}

function Problem({ text, onRetry }: { text: string; onRetry: () => void }) {
  return (
    <div role="alert" className="plate flex max-w-[70ch] flex-col items-start gap-4 p-7">
      <div className="flex flex-col gap-1">
        <h2 className="text-2xl font-bold">PriAI could not open your AIs</h2>
        <p className="wrap-anywhere text-warning">{text}</p>
        <p>If trying again doesn't help, close PriAI and open it again.</p>
      </div>
      <Button kind="blue" onClick={onRetry}>
        Try again
      </Button>
    </div>
  )
}
