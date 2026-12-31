import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import type { AI, Chapter, KnownFile, Result, Turn } from '../../shared/types'
import { toBooks } from './books'
import { count, day, fileSize } from './text'
import { Button, Page } from './ui'

/** What the chat starts with. */
export type ChatStart = { ask: string } | { show: Turn } | null

type Props = {
  ai: AI
  sidebar: ReactNode
  onBack: () => void
  onFiles: () => void
  onChat: (start: ChatStart) => void
}

const MOST_QUESTIONS = 7
const MOST_CHAPTERS = 6

/** The front page of one AI. */
export function Overview({ ai, sidebar, onBack, onFiles, onChat }: Props) {
  const [question, setQuestion] = useState('')
  const [chat, setChat] = useState<Result<Turn[]> | null>(null)

  useEffect(() => {
    let active = true
    window.priai.getChat(ai.id).then((result) => active && setChat(result))
    // The user is likely to ask something next.
    window.priai.prepareChat()
    return () => {
      active = false
    }
  }, [ai.id])

  const files = ai.files ?? []
  const books = toBooks(ai.name, files)
  const turns = chat?.ok ? chat.data : []
  const saved = turns.filter((turn) => turn.saved).toReversed()
  const asked = newestQuestions(turns.filter((turn) => !turn.saved))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const text = question.trim()
    onChat(text ? { ask: text } : null)
  }

  return (
    <Page
      title={ai.name}
      ai={{ name: ai.name, files }}
      back={<Button onClick={onBack}>All AIs</Button>}
      actions={
        <>
          <Button onClick={() => onChat(null)}>Open chat</Button>
          <Button onClick={onFiles}>Files and details</Button>
        </>
      }
      sidebar={sidebar}
    >
      <main className="mx-auto flex max-w-[1240px] flex-col gap-8 px-9 py-8">
        <AskBox value={question} onChange={setQuestion} onSubmit={submit} name={ai.name} />

        <div className="grid items-start gap-x-8 gap-y-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          <section className="flex flex-col gap-3">
            <h2 className="text-[22px] leading-tight font-bold">What it has read</h2>
            {(ai.subject || ai.description) && (
              <p className="text-soft wrap-anywhere">
                {[ai.subject, ai.description].filter(Boolean).join('. ')}
              </p>
            )}
            <ul className="flex flex-col gap-3.5">
              {files.map((file, i) => (
                <FileCard key={file.id} file={file} color={books[i].color} />
              ))}
            </ul>
          </section>

          <div className="flex flex-col gap-8">
            {saved.length > 0 && (
              <section className="flex flex-col gap-3">
                <h2 className="text-[22px] leading-tight font-bold">Saved</h2>
                <Questions turns={saved} onOpen={(turn) => onChat({ show: turn })} />
              </section>
            )}
            <section className="flex flex-col gap-3">
              <h2 className="text-[22px] leading-tight font-bold">Asked before</h2>
              {chat?.ok === false && <p className="text-warning wrap-anywhere">{chat.problem}</p>}
              {chat?.ok && asked.length === 0 && (
                <p className="text-soft">Nothing yet. Your questions will be here, so you can open an answer again.</p>
              )}
              <Questions turns={asked} onOpen={(turn) => onChat({ show: turn })} />
            </section>
          </div>
        </div>
      </main>
    </Page>
  )
}

function Questions({ turns, onOpen }: { turns: Turn[]; onOpen: (turn: Turn) => void }) {
  return (
    <ul className="flex flex-col gap-3.5">
      {turns.map((turn) => (
        <li key={turn.asked_at} className="flex">
          <button
            type="button"
            onClick={() => onOpen(turn)}
            className="key min-h-13 w-full justify-start px-4.5 py-2 text-left leading-snug font-medium"
          >
            <span className="line-clamp-2 wrap-anywhere">{turn.question}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function FileCard({ file, color }: { file: KnownFile; color: string }) {
  const [showsAll, setShowsAll] = useState(false)
  const { chapters } = file
  // One more line is not worth a button.
  const isLong = chapters.length > MOST_CHAPTERS + 1
  const first = Math.min(firstRealChapter(chapters), chapters.length - MOST_CHAPTERS)
  const shown = isLong && !showsAll ? chapters.slice(first, first + MOST_CHAPTERS) : chapters

  return (
    <li className="card flex min-h-19 overflow-hidden rounded-l-sm">
      <span aria-hidden="true" style={{ backgroundColor: color }} className="spine w-4.5 flex-none" />
      <div className="flex min-w-0 flex-1 flex-col justify-center gap-2 px-5 py-3">
        <div className="flex flex-wrap items-center justify-between gap-x-5">
          <h3 className="text-[19px] leading-snug font-bold wrap-anywhere">{file.name}</h3>
          <span className="text-base text-soft">
            {[
              chapters.length > 0 && count(chapters.length, 'chapter'),
              file.size !== null && fileSize(file.size),
              file.added && `added ${day(file.added)}`
            ]
              .filter(Boolean)
              .join(', ')}
          </span>
        </div>
        {chapters.length > 0 && (
          <ol className="flex flex-col text-base">
            {shown.map((chapter, i) => (
              <li key={i} className="flex justify-between gap-5 border-t border-line py-1.5">
                <span className="wrap-anywhere">{chapter.title}</span>
                {chapter.page !== null && (
                  <span className="flex-none text-soft">page {chapter.page}</span>
                )}
              </li>
            ))}
          </ol>
        )}
        {isLong && (
          <div className="pt-1 pb-1.5">
            <Button size="small" aria-expanded={showsAll} onClick={() => setShowsAll(!showsAll)}>
              {showsAll ? 'Show fewer' : `Show all ${chapters.length} chapters`}
            </Button>
          </div>
        )}
      </div>
    </li>
  )
}

/** Books start with a title page, a license and thanks. Those are far shorter than its chapters. */
function firstRealChapter(chapters: Chapter[]): number {
  const pages = chapters.map(({ page }) => page ?? 0)
  const average = (pages[pages.length - 1] - pages[0]) / chapters.length
  const found = pages.findIndex((page, i) => pages[i + 1] - page > average / 4)
  return Math.max(0, found)
}

/** Newest first, and a question that was asked twice only once. */
function newestQuestions(turns: Turn[]): Turn[] {
  const seen = new Set<string>()
  return turns
    .toReversed()
    .filter(({ question, match }) => {
      if (match === 'talk') return false
      const key = question.trim().toLowerCase()
      return !seen.has(key) && seen.add(key)
    })
    .slice(0, MOST_QUESTIONS)
}

type AskBoxProps = {
  value: string
  onChange: (value: string) => void
  onSubmit: (event: FormEvent) => void
  name: string
}

function AskBox({ value, onChange, onSubmit, name }: AskBoxProps) {
  return (
    <form onSubmit={onSubmit} className="card flex items-center gap-3 p-3.5 pb-4.5">
      <input
        type="text"
        aria-label={`Ask ${name}`}
        placeholder={`Ask ${name} anything from its files`}
        autoFocus
        autoComplete="off"
        maxLength={2000}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="well h-15 min-w-0 flex-1 px-5 text-[21px]"
      />
      <Button type="submit" kind="blue" size="large">
        Ask
      </Button>
    </form>
  )
}
