import { useEffect, useState, type ReactNode } from 'react'
import type { Look, ModelChoice, Storage } from '../../shared/types'
import { Download } from './ModelPanel'
import { count, fileSize } from './text'
import { Button, Page } from './ui'
import type { ModelState } from './useModel'

const LOOKS: { look: Look; text: string }[] = [
  { look: 'system', text: 'Same as my Mac' },
  { look: 'light', text: 'Light' },
  { look: 'dark', text: 'Dark' }
]

export function Settings({ state, onBack }: { state: ModelState; onBack: () => void }) {
  const [look, setLook] = useState<Look | null>(null)
  const [storage, setStorage] = useState<Storage | null>(null)
  const [version, setVersion] = useState('')

  useEffect(() => {
    window.priai.getLook().then(setLook)
    window.priai.getVersion().then(setVersion)
    window.priai.getStorage().then((result) => {
      if (result.ok) setStorage(result.data)
    })
  }, [])

  return (
    <Page title="Settings" back={<Button onClick={onBack}>All AIs</Button>}>
      <main className="mx-auto grid max-w-[1360px] items-start gap-7 px-10 py-8 min-[960px]:grid-cols-2">
        <div className="flex flex-col gap-7">
          <Section title="Look">
            <fieldset className="grid grid-cols-3 gap-4">
              <legend className="sr-only">Choose a look</legend>
              {LOOKS.map((choice) => (
                <label
                  key={choice.look}
                  className={`key flex-col gap-3 p-3 leading-tight has-focus-visible:outline-3 has-focus-visible:outline-offset-3 has-focus-visible:outline-blue ${look === choice.look ? 'key-on' : ''}`}
                >
                  <input
                    type="radio"
                    name="look"
                    checked={look === choice.look}
                    onChange={() => {
                      setLook(choice.look)
                      window.priai.setLook(choice.look)
                    }}
                    className="sr-only"
                  />
                  <LookPicture look={choice.look} />
                  {choice.text}
                </label>
              ))}
            </fieldset>
          </Section>

          <Section title="Storage">
            <Row
              title={
                storage
                  ? `Your ${storage.ais === 1 ? 'AI uses' : `${count(storage.ais, 'AI')} use`} ${fileSize(storage.bytes)}`
                  : 'Looking…'
              }
              text={storage?.folder ?? ''}
            >
              <Button onClick={() => window.priai.showStorage()}>Show in Finder</Button>
            </Row>
          </Section>

          <Section title="About">
            <Row title={`PriAI version ${version}`} text="Your files and questions never leave this Mac." />
            <Row title="Free software" text="Under the AGPL-3.0 license. Everyone can read, change and share the code.">
              <Button onClick={() => window.priai.showSource()}>Source code</Button>
            </Row>
          </Section>
        </div>

        <Section title="Answer model">
          <AnswerModel state={state} />
        </Section>
      </main>
    </Page>
  )
}

/** A small home screen in that look. */
function LookPicture({ look }: { look: Look }) {
  return (
    <span aria-hidden="true" className="flex h-24 w-full overflow-hidden rounded-md border border-field">
      {look !== 'dark' && <SmallHome page="#f3f5f9" wall="#1f2e57" text="#17223b" />}
      {look !== 'light' && <SmallHome page="#131b2e" wall="#0c1326" text="#e9edf7" />}
    </span>
  )
}

function SmallHome({ page, wall, text }: { page: string; wall: string; text: string }) {
  return (
    <span className="flex min-w-0 flex-1 flex-col" style={{ background: page }}>
      <span className="m-2 h-1.5 w-1/2 rounded-full" style={{ background: text }} />
      <span className="flex flex-1 items-end gap-0.5 border-b-4 border-lip px-2 pt-2" style={{ background: wall }}>
        {[1, 2, 3].map((color) => (
          <span
            key={color}
            style={{ backgroundColor: `var(--color-book-${color})`, height: `${100 - color * 12}%` }}
            className="spine w-2.5 rounded-t-xs"
          />
        ))}
      </span>
    </span>
  )
}

function AnswerModel({ state }: { state: ModelState }) {
  const [choices, setChoices] = useState<ModelChoice[] | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const { model } = state

  const name = model?.name
  const isDownloading = model?.download != null

  // Also after another one was chosen or downloaded.
  useEffect(() => {
    if (isDownloading) return
    window.priai.getModelChoices().then((result) => {
      if (result.ok) setChoices(result.data)
      setProblem(result.ok ? null : result.problem)
    })
  }, [isDownloading, name])

  if (!model) return <p className="text-soft">Looking…</p>

  const shownProblem = problem ?? state.problem

  return (
    <div className="flex flex-col gap-5">
      <p className="text-soft">Writes the answers, on this Mac and without internet.</p>

      {shownProblem && (
        <p role="alert" className="text-warning wrap-anywhere">
          {shownProblem}
        </p>
      )}

      {model.download && (
        <div>
          <p className="mb-1.5 font-semibold">{model.download.title}</p>
          <Download download={model.download} onStop={state.stop} />
        </div>
      )}

      {!problem && (
        <ul className="flex flex-col border-t border-line">
          {choices === null && <li className="py-5 text-soft">Looking…</li>}
          {choices?.map((choice) => (
            <li
              key={choice.name}
              className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-line py-4.5 last:border-b-0"
            >
              <div className="min-w-0 flex-[1_1_260px]">
                <p className="text-lg font-semibold wrap-anywhere">{choice.title}</p>
                <p className="text-soft">
                  {choice.about} {fileSize(choice.bytes)}.
                </p>
                {choice.warning && <p className="text-warning">{choice.warning}</p>}
              </div>
              {choice.chosen && choice.installed ? (
                <span className="px-3 font-semibold text-good">In use</span>
              ) : choice.installed ? (
                <Button onClick={() => state.choose(choice.name)}>Use this one</Button>
              ) : (
                <Button disabled={isDownloading} onClick={() => state.download(choice.name)}>
                  Download
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card flex flex-col gap-4 px-7 pt-5.5 pb-7">
      <h2 className="text-[22px] leading-tight font-bold">{title}</h2>
      {children}
    </section>
  )
}

function Row({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4">
      <div className="min-w-0 flex-[1_1_260px]">
        <p className="text-lg font-semibold">{title}</p>
        <p className="text-soft wrap-anywhere">{text}</p>
      </div>
      {children}
    </div>
  )
}
