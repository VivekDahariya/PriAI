import type { Build } from '../../shared/types'
import { BookRow } from './BookRow'
import { Bay } from './Shelf'
import { count, duration, shortList, withoutType } from './text'
import { Button, Page } from './ui'

type Props = {
  build: Build
  onStop: () => void
  onHome: () => void
  /** Opens the chat with the finished AI. */
  onOpen: () => void
}

const TITLES = {
  new: (name: string) => `Building ${name}`,
  add: (name: string) => `Adding to ${name}`,
  again: (name: string) => `Building ${name} again`
}

const STEPS = [
  { stages: ['starting', 'reading'], text: 'Reading your files' },
  { stages: ['learning'], text: 'Learning from each file' },
  { stages: ['saving'], text: 'Saving your AI' }
]

export function Building({ build, onStop, onHome, onOpen }: Props) {
  const isDone = build.state === 'done'

  return (
    <Page
      title={isDone ? `${build.name} is ready` : TITLES[build.kind](build.name)}
      back={<Button onClick={onHome}>{isDone ? 'All AIs' : 'Go to home while it builds'}</Button>}
      actions={
        !isDone && (
          <Button onClick={onStop} disabled={build.stopping}>
            {build.stopping ? 'Stopping…' : 'Stop building'}
          </Button>
        )
      }
    >
      <main className="mx-auto flex min-h-full max-w-[1360px] flex-wrap items-stretch gap-8 px-10 py-9">
        <div className="card flex min-w-0 flex-[1_1_400px] flex-col items-start justify-center gap-9 px-8 py-9">
          {isDone ? <Ready build={build} onOpen={onOpen} /> : <Progress build={build} />}
        </div>
        <div className="flex min-h-115 min-w-0 flex-[1.15_1_440px] flex-col">
          <Bay fills>
            <BookRow large aiName={build.name} files={build.files} done={build.files.map((file) => file.done)} />
          </Bay>
        </div>
      </main>
    </Page>
  )
}

function Progress({ build }: { build: Build }) {
  const step = STEPS.findIndex(({ stages }) => stages.includes(build.stage))

  return (
    <>
      <div className="flex w-full flex-col gap-2.5">
        <div className="flex items-baseline justify-between gap-4 text-xl font-semibold">
          <span className="wrap-anywhere">{nowDoing(build)}</span>
          <span className="text-[44px] leading-none font-bold tracking-[-0.02em]">{build.percent}%</span>
        </div>
        <div
          role="progressbar"
          aria-label="Build progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={build.percent}
          className="h-5 overflow-hidden rounded-full bg-line shadow-[inset_0_3px_4px_rgb(10_18_45/0.2)]"
        >
          <div
            style={{ width: `${build.percent}%` }}
            className="h-full rounded-full bg-linear-to-b from-[#4767ee] to-[#2342c9] motion-safe:transition-[width] motion-safe:duration-500"
          />
        </div>
        <p className="text-soft">{timeLeft(build)}</p>
      </div>

      <ol className="flex flex-col gap-4.5 text-[21px]">
        {STEPS.map(({ text }, i) => (
          <li
            key={text}
            aria-current={i === step ? 'step' : undefined}
            className={`flex items-center gap-3.5 ${i === step ? 'font-semibold' : 'text-soft'}`}
          >
            {i < step ? (
              <Tick />
            ) : (
              <span
                aria-hidden="true"
                className={`size-5.5 flex-none rounded-full ${i === step ? 'border-6 border-blue bg-panel' : 'border-2 border-field'}`}
              />
            )}
            {text}
          </li>
        ))}
      </ol>
    </>
  )
}

function Ready({ build, onOpen }: Pick<Props, 'build' | 'onOpen'>) {
  const files = build.files.length
  const isAdded = build.kind === 'add'
  const withPictures = build.files.filter((file) => file.picture_pages.length > 0)

  return (
    <>
      <div className="flex flex-col gap-3">
        <h2 className="text-[38px] leading-[1.05] font-bold tracking-[-0.02em]">Now ask it something</h2>
        <p className="text-[19px] text-soft">
          It read {isAdded ? count(files, 'new file') : files === 1 ? 'your file' : files === 2 ? 'both files' : `all ${files} files`} in {duration(build.seconds)}. You can turn the
          internet off and it will still answer.
        </p>
      </div>

      <Button kind="blue" size="large" onClick={onOpen}>
        Open {build.name}
      </Button>

      {withPictures.length > 0 && (
        <div className="flex w-full items-start gap-3.5 rounded-lg bg-notice px-5 py-4.5">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            className="mt-px size-6 flex-none fill-none stroke-notice-ink stroke-[2.2]"
            strokeLinecap="round"
          >
            <circle cx="12" cy="12" r="9.5" />
            <path d="M12 7v6M12 16.6v.2" />
          </svg>
          <ul className="flex min-w-0 flex-col gap-3">
            {withPictures.map(({ name, picture_pages: pages }, i) => (
              <li key={i}>
                <p className="font-semibold wrap-anywhere">
                  {count(pages.length, 'page')} in {name} {pages.length === 1 ? 'has' : 'have'} no text
                </p>
                <p className="text-notice-ink">
                  {pages.length === 1
                    ? `Page ${pages[0]} is a picture, so ${build.name} can't use it yet.`
                    : `Pages ${shortList(pages)} are pictures, so ${build.name} can't use them yet.`}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

function Tick() {
  return (
    <svg
      aria-label="Done"
      role="img"
      viewBox="0 0 22 22"
      className="size-5.5 flex-none fill-none stroke-blue stroke-[2.8]"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 11.5l5 5 9-11" />
    </svg>
  )
}

function nowDoing(build: Build): string {
  if (build.stopping) return 'Stopping…'
  if (build.stage === 'saving') return 'Saving your AI'

  const file = build.file === null ? null : build.files[build.file]
  if (!file) return 'Getting ready'

  const title = withoutType(file.name)
  if (build.stage === 'reading') return `Reading ${title}`
  const place = build.page ? `, page ${build.page}` : ''
  return `${build.action === 'linking' ? 'Linking ideas in' : 'Learning'} ${title}${place}`
}

function timeLeft(build: Build): string {
  if (build.stage === 'starting') return 'This takes a few seconds the first time.'
  if (build.seconds_left === null) return 'Big books take longer.'
  if (build.seconds_left < 10) return 'Almost done.'
  return `About ${duration(build.seconds_left)} left. Big books take longer.`
}
