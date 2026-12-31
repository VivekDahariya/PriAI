import type { ReactNode } from 'react'
import type { Model } from '../../shared/types'
import { duration, fileSize } from './text'
import { Button } from './ui'
import type { ModelState } from './useModel'

/** On the home screen, until answers can be written. */
export function ModelPanel({ state }: { state: ModelState }) {
  const { model, problem } = state
  if (!model) return null

  if (!model.has_ollama) {
    return (
      <Panel
        title="Get Ollama"
        text="PriAI needs this free app to run the model that writes the answers. Install it, open it once, and come back here."
        problem={problem}
      >
        <div className="flex flex-wrap gap-3">
          <Button kind="blue" onClick={() => window.priai.getOllama()}>
            Get Ollama
          </Button>
          <Button onClick={state.check}>Check again</Button>
        </div>
      </Panel>
    )
  }

  return (
    <Panel
      title="Get the answer model"
      text={`PriAI needs it to write answers.${model.bytes ? ` It is a ${fileSize(model.bytes)} download, needed only once.` : ''} After that you don't need the internet.`}
      problem={problem}
    >
      {model.download ? (
        <>
          <Download download={model.download} onStop={state.stop} />
          <p className="text-soft">You can build an AI while this downloads.</p>
        </>
      ) : (
        <div>
          <Button kind="blue" onClick={() => state.download(model.name)}>
            {problem ? 'Try again' : 'Download'}
          </Button>
        </div>
      )}
    </Panel>
  )
}

type PanelProps = { title: string; text: string; problem: string | null; children: ReactNode }

function Panel({ title, text, problem, children }: PanelProps) {
  return (
    <section className="plate flex flex-col gap-4.5 p-6 pb-7">
      <div className="flex flex-col gap-1">
        <h2 className="text-2xl leading-tight font-bold">{title}</h2>
        <p className="text-soft">{text}</p>
      </div>
      {problem && (
        <p role="alert" className="text-warning wrap-anywhere">
          {problem}
        </p>
      )}
      {children}
    </section>
  )
}

export function Download({
  download,
  onStop
}: {
  download: NonNullable<Model['download']>
  onStop: () => void
}) {
  const percent = Math.floor((download.done / download.bytes) * 100)

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap justify-between gap-x-4 font-semibold">
        <span>
          {download.done === 0
            ? 'Starting the download'
            : `Downloading, ${gigabytes(download.done)} of ${gigabytes(download.bytes)} GB`}
        </span>
        <span>{percent}%</span>
      </div>
      <div
        role="progressbar"
        aria-label={`Download of ${download.title}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        className="h-3 overflow-hidden rounded-full bg-line"
      >
        <div
          style={{ width: `${percent}%` }}
          className="h-full bg-button motion-safe:transition-[width] motion-safe:duration-500"
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-soft">
          {download.seconds_left !== null && `About ${duration(Math.max(1, download.seconds_left))} left`}
        </span>
        <Button onClick={onStop}>Stop</Button>
      </div>
    </div>
  )
}

function gigabytes(bytes: number): string {
  return (bytes / 1_000_000_000).toFixed(1)
}
