import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import type { AI, Source, Turn } from '../../shared/types'
import { AnswerText } from './AnswerText'
import { toBooks } from './books'
import { FigureCard } from './FigureCard'
import type { ChatStart } from './Overview'
import { count, withoutType } from './text'
import { Button, Page } from './ui'

/** The question that is being answered. */
type Current = {
  question: string
  text: string
  /** Set once the answer is complete, while the files are being compared. */
  turn: Turn | null
}

/** A source that the user wants to read. Its ID stays the same when the chat is loaded again. */
type Opened = { id: string; source: Source }

type Props = {
  ai: AI
  /** A question to ask, or an earlier answer to show, right away. */
  start: ChatStart
  sidebar: ReactNode
  onBack: () => void
  onFiles: () => void
}

export function Chat({ ai, start, sidebar, onBack, onFiles }: Props) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [current, setCurrent] = useState<Current | null>(null)
  const [question, setQuestion] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  /** Shown on the right, in place of the saved answers. */
  const [opened, setOpened] = useState<Opened | null>(null)
  /** The earlier answer that the user wants to see. A new object scrolls again. */
  const [scrollTo, setScrollTo] = useState<{ askedAt: string } | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const atEnd = useRef(true)

  const colors = useMemo(
    () => new Map(toBooks(ai.name, ai.files ?? []).map((book, i) => [ai.files![i].name, book.color])),
    [ai]
  )
  const colorOf = (source: Source) => colors.get(source.file) ?? 'var(--color-soft)'

  useEffect(() => {
    let active = true
    window.priai.getChat(ai.id).then((result) => {
      if (!active) return
      if (result.ok) {
        // A question can be asked before this arrives.
        setTurns((newer) => [...result.data, ...newer])
        const shown = start && 'show' in start ? start.show.asked_at : null
        if (shown) scrollToAnswer(shown)
      } else {
        setProblem(result.problem)
      }
      if (start && 'ask' in start) ask(start.ask)
    })
    window.priai.prepareChat().then((result) => {
      if (!active) return
      const text = result.ok ? result.data.problem : result.problem
      if (text) setProblem(text)
    })
    return () => {
      active = false
      window.priai.stopAnswer()
    }
  }, [ai.id])

  // Follows the answer down, unless the user scrolled up to read something.
  useEffect(() => {
    if (atEnd.current && list.current) list.current.scrollTop = list.current.scrollHeight
  }, [turns, current])

  useEffect(() => {
    if (scrollTo) document.getElementById(scrollTo.askedAt)?.scrollIntoView()
  }, [scrollTo])

  const scrollToAnswer = (askedAt: string) => {
    atEnd.current = false
    setScrollTo({ askedAt })
  }

  const save = async (turn: Turn, saved: boolean) => {
    const result = await window.priai.saveAnswer(ai.id, turn.asked_at, saved)
    if (result.ok) {
      setTurns(result.data)
    } else {
      setProblem(result.problem)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const text = question.trim()
    if (text && !current) ask(text)
  }

  const ask = async (text: string) => {
    setQuestion('')
    setProblem(null)
    setOpened(null)
    setCurrent({ question: text, text: '', turn: null })
    atEnd.current = true

    let finished = false
    await window.priai.ask(ai.id, text, (answer) => {
      if (answer.type === 'text') {
        setCurrent((now) => now && { ...now, text: now.text + answer.text })
      } else if (answer.type === 'answer') {
        setCurrent((now) => now && { ...now, turn: answer.turn })
        finished = true
      } else if (answer.type === 'end') {
        // Saving another answer at this moment already brought it.
        setTurns((before) => [...before.filter(({ asked_at }) => asked_at !== answer.turn.asked_at), answer.turn])
        setCurrent(null)
      } else {
        setProblem(answer.problem)
      }
    })

    // Stopped or failed: the question goes back, so it can be asked again.
    setCurrent(null)
    if (!finished) setQuestion((typed) => typed || text)
    input.current?.focus()
  }

  const saved = turns.filter((turn) => turn.saved)
  const shown = current?.turn ? [...turns, current.turn] : turns

  const clear = async () => {
    const kept = saved.length > 0 ? ' Saved answers stay.' : ''
    if (!window.confirm(`Delete the questions and answers of ${ai.name}?${kept}`)) return
    const result = await window.priai.clearChat(ai.id)
    if (result.ok) {
      setTurns(result.data)
      setOpened(null)
    } else {
      setProblem(result.problem)
    }
  }

  return (
    <Page
      isFixed
      title={ai.name}
      ai={{ name: ai.name, files: ai.files ?? [] }}
      back={<Button onClick={onBack}>All AIs</Button>}
      actions={
        <>
          {turns.length > saved.length && (
            <Button disabled={current !== null} onClick={clear}>
              Clear chat
            </Button>
          )}
          <Button onClick={onFiles}>Files and details</Button>
        </>
      }
      sidebar={sidebar}
    >
      <div className="flex min-h-0 flex-1 flex-col bg-panel text-lg leading-normal lg:flex-row">
        <main className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div
            ref={list}
            onScroll={(event) => {
              const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
              atEnd.current = scrollHeight - scrollTop - clientHeight < 60
            }}
            className="min-h-0 flex-1 overflow-y-auto px-9 py-7"
          >
            <div className="mx-auto flex max-w-190 flex-col gap-10">
              {turns.length === 0 && !current && (
                <p className="pt-2 text-[21px] text-soft">
                  Ask anything that is in the files of {ai.name}. It answers only from them and shows you where it
                  found the answer.
                </p>
              )}
              {shown.map((turn) => (
                <div key={turn.asked_at} id={turn.asked_at} className="scroll-mt-6">
                  <Answer
                    ai={ai}
                    turn={turn}
                    colorOf={colorOf}
                    openedId={opened?.id ?? null}
                    onOpen={(next) => setOpened(next.id === opened?.id ? null : next)}
                    onSave={(isSaved) => save(turn, isSaved)}
                    onFiles={onFiles}
                    isComparing={turn === current?.turn}
                  />
                </div>
              ))}
              {current && !current.turn && (
                <section aria-busy="true" className="flex flex-col gap-4">
                  <Question text={current.question} />
                  {current.text ? (
                    <AnswerText text={current.text} />
                  ) : (
                    <p role="status" className="text-soft">
                      Reading your files…
                    </p>
                  )}
                </section>
              )}
            </div>
          </div>

          <form onSubmit={submit} className="flex flex-none flex-col gap-3 px-9 pt-2 pb-7">
            <div className="mx-auto flex w-full max-w-190 flex-col gap-3">
              {problem && (
                <p role="alert" className="text-base text-warning wrap-anywhere">
                  {problem}
                </p>
              )}
              <div className="card flex items-center gap-3 p-2.5 pb-3.5">
                <input
                  id="question"
                  ref={input}
                  type="text"
                  aria-label={`Ask ${ai.name}`}
                  autoFocus
                  autoComplete="off"
                  maxLength={2000}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  placeholder="Add “for 5 marks” for an answer in points"
                  className="well h-14 min-w-0 flex-1 px-4"
                />
                {current ? (
                  <Button key="stop" size="large" onClick={() => window.priai.stopAnswer()}>
                    Stop
                  </Button>
                ) : (
                  <Button key="ask" type="submit" kind="blue" size="large">
                    Ask
                  </Button>
                )}
              </div>
            </div>
          </form>
        </main>

        {opened ? (
          <aside
            aria-label="Source"
            className="flex max-h-[45vh] flex-none flex-col gap-5 overflow-y-auto border-t border-line bg-ground p-5.5 lg:max-h-none lg:w-92 lg:border-t-0 lg:border-l"
          >
            <div className="flex justify-between gap-3">
              <button type="button" onClick={() => setOpened(null)} className="key min-h-10 gap-2.5 px-4 text-base">
                <Star isFilled />
                {saved.length > 0 ? `Saved (${saved.length})` : 'Saved'}
              </button>
              <Button size="small" onClick={() => setOpened(null)}>
                Close
              </Button>
            </div>
            <Passage key={opened.id} source={opened.source} color={colorOf(opened.source)} />
          </aside>
        ) : (
          <aside
            aria-label="Saved answers"
            className="hidden w-92 flex-none flex-col gap-4 overflow-y-auto border-l border-line bg-ground p-5.5 lg:flex"
          >
            <h2 className="text-xl leading-tight font-bold">Saved</h2>
            {saved.length === 0 && (
              <p className="text-base text-soft">
                Press Save under an answer to keep it. It stays here when you clear the chat.
              </p>
            )}
            <ul className="flex flex-col gap-3.5">
              {saved.map((turn) => (
                <li key={turn.asked_at} className="flex">
                  <button
                    type="button"
                    onClick={() => scrollToAnswer(turn.asked_at)}
                    className="key min-h-12 w-full justify-start px-4 py-2 text-left text-base leading-snug font-medium"
                  >
                    <span className="line-clamp-3 wrap-anywhere">{turn.question}</span>
                  </button>
                </li>
              ))}
            </ul>
          </aside>
        )}
      </div>
    </Page>
  )
}

function Question({ text }: { text: string }) {
  return (
    <h2 className="mb-1 max-w-[85%] self-end rounded-[16px_16px_4px_16px] bg-drop-over px-5 py-3 text-[21px] leading-[1.3] font-semibold wrap-anywhere">
      {text}
    </h2>
  )
}

type AnswerProps = {
  ai: AI
  turn: Turn
  colorOf: (source: Source) => string
  openedId: string | null
  onOpen: (opened: Opened) => void
  onSave: (saved: boolean) => void
  onFiles: () => void
  isComparing: boolean
}

function Answer({ ai, turn, colorOf, openedId, onOpen, onSave, onFiles, isComparing }: AnswerProps) {
  const [showsMore, setShowsMore] = useState(false)
  const [first, ...more] = turn.sources
  const figures = turn.figures ?? []
  // It is written down when the comparison has ended.
  const canBeSaved = !isComparing && turn.match !== 'none' && turn.match !== 'talk'

  return (
    <section className="flex flex-col gap-4">
      <Question text={turn.question} />

      {turn.match === 'none' ? (
        <p>This isn't in your files, so {ai.name} can't answer it.</p>
      ) : (
        <AnswerText text={turn.answer} />
      )}

      {turn.match !== 'none' && !!turn.left_out && (
        <p className="text-base text-soft">
          {turn.left_out === 1 ? '1 sentence was' : `${turn.left_out} sentences were`} left out, because your files don't
          say {turn.left_out === 1 ? 'it' : 'them'}.
        </p>
      )}

      {figures.length > 0 && (
        <div className="flex flex-wrap items-start gap-4">
          {figures.map((figure) => (
            <FigureCard key={`${figure.id} ${figure.page} ${figure.box}`} aiId={ai.id} figure={figure} />
          ))}
        </div>
      )}

      {turn.disagreement.length > 0 && (
        <div className="flex flex-col gap-3">
          <p className="font-semibold">Your files don't agree on this:</p>
          {turn.disagreement.map((source, i) => (
            <button
              key={i}
              type="button"
              aria-pressed={openedId === `${turn.asked_at} says ${i}`}
              onClick={() => onOpen({ id: `${turn.asked_at} says ${i}`, source })}
              className="flex cursor-pointer gap-4 text-left"
            >
              <span
                aria-hidden="true"
                style={{ background: colorOf(source) }}
                className="w-3 flex-none self-stretch rounded-xs"
              />
              <span className="wrap-anywhere">
                <span className="font-semibold">
                  {withoutType(source.file)}, {source.place}:
                </span>{' '}
                {source.says}
              </span>
            </button>
          ))}
        </div>
      )}

      <div className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {turn.match !== 'talk' && <Match match={turn.match} />}
          {turn.match === 'none' && (
            <Button size="small" onClick={onFiles}>
              Add a file that covers it
            </Button>
          )}
        </div>
        {(first || canBeSaved) && (
          <div className="flex flex-wrap gap-x-3 gap-y-3.5 pb-1">
            {first && (
              <SourceButton
                source={first}
                color={colorOf(first)}
                isOpen={openedId === `${turn.asked_at} 0`}
                onClick={() => onOpen({ id: `${turn.asked_at} 0`, source: first })}
              />
            )}
            {more.length > 0 && (
              <button
                type="button"
                aria-expanded={showsMore}
                onClick={() => setShowsMore(!showsMore)}
                className={`key min-h-11.5 gap-2 rounded-[9px] px-4 text-base ${showsMore ? 'key-on' : ''}`}
              >
                {count(more.length, 'more source')}
                <svg
                  aria-hidden="true"
                  viewBox="0 0 12 12"
                  className={`size-3 flex-none fill-none stroke-current stroke-2 ${showsMore ? 'rotate-180' : ''}`}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M2 4l4 4 4-4" />
                </svg>
              </button>
            )}
            {canBeSaved && (
              <button
                type="button"
                aria-pressed={!!turn.saved}
                onClick={() => onSave(!turn.saved)}
                className={`key min-h-11.5 gap-2.5 rounded-[9px] px-4 text-base ${turn.saved ? 'key-on' : ''}`}
              >
                <Star isFilled={!!turn.saved} />
                {turn.saved ? 'Saved' : 'Save'}
              </button>
            )}
          </div>
        )}
        {showsMore && (
          <MoreSources
            sources={more}
            colorOf={colorOf}
            isOpen={(i) => openedId === `${turn.asked_at} ${i + 1}`}
            onClick={(i) => onOpen({ id: `${turn.asked_at} ${i + 1}`, source: more[i] })}
          />
        )}
        {isComparing && (
          <p role="status" className="text-base text-soft">
            Checking if your files agree…
          </p>
        )}
      </div>
    </section>
  )
}

type SourceButtonProps = { source: Source; color: string; isOpen: boolean; onClick: () => void }

function SourceButton({ source, color, isOpen, onClick }: SourceButtonProps) {
  return (
    <button
      type="button"
      aria-pressed={isOpen}
      onClick={onClick}
      className={`key min-h-11.5 justify-start gap-3 overflow-hidden rounded-[9px] pr-4 text-left text-base ${isOpen ? 'key-on' : ''}`}
    >
      <span aria-hidden="true" style={{ backgroundColor: color }} className="spine w-3.5 flex-none self-stretch" />
      <span className="py-1.5 wrap-anywhere">
        {withoutType(source.file)}, {source.place}
      </span>
    </button>
  )
}

type MoreSourcesProps = {
  sources: Source[]
  colorOf: (source: Source) => string
  isOpen: (index: number) => boolean
  onClick: (index: number) => void
}

function MoreSources({ sources, colorOf, isOpen, onClick }: MoreSourcesProps) {
  const list = useRef<HTMLUListElement>(null)

  useEffect(() => {
    list.current?.scrollIntoView({ block: 'nearest' })
  }, [])

  return (
    <ul ref={list} className="card flex max-h-72 max-w-140 scroll-mb-5 flex-col overflow-y-auto">
      {sources.map((source, i) => (
        <li key={i} className="flex border-t border-line first:border-t-0">
          <button
            type="button"
            aria-pressed={isOpen(i)}
            onClick={() => onClick(i)}
            className={`flex w-full cursor-pointer gap-3.5 text-left text-base leading-snug focus-visible:-outline-offset-3 ${isOpen(i) ? 'bg-drop-over' : 'hover:bg-drop'}`}
          >
            <span aria-hidden="true" style={{ backgroundColor: colorOf(source) }} className="spine w-2.5 flex-none" />
            <span className="min-w-0 flex-1 py-2.5 pr-4">
              <span className="block font-semibold wrap-anywhere">
                {withoutType(source.file)}, {source.place}
              </span>
              {/* Two sources can be on the same page. */}
              <span className="block truncate text-soft">{source.key}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function Star({ isFilled }: { isFilled: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      className={`size-4.5 flex-none stroke-[1.7] ${isFilled ? 'fill-book-3 stroke-book-3' : 'fill-none stroke-current'}`}
      strokeLinejoin="round"
    >
      <path d="M10 2.2l2.4 5 5.4.7-4 3.8 1 5.4-4.8-2.7-4.8 2.7 1-5.4-4-3.8 5.4-.7z" />
    </svg>
  )
}

const MATCHES = {
  strong: { text: 'Strong match in your files', color: 'text-good', icon: 'M3 9.5l4 4 8-9' },
  weak: { text: 'Weak match in your files. Check the source.', color: 'text-warning', icon: 'M9 3.5v7M9 14v.2' },
  none: { text: 'No match in your files', color: 'text-warning', icon: 'M4 4l10 10M14 4L4 14' }
}

function Match({ match }: { match: keyof typeof MATCHES }) {
  const { text, color, icon } = MATCHES[match]
  return (
    <p className={`flex items-center gap-2.5 text-base font-semibold ${color}`}>
      <svg
        aria-hidden="true"
        viewBox="0 0 18 18"
        className="size-4.5 flex-none fill-none stroke-current stroke-[2.4]"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d={icon} />
      </svg>
      {text}
    </p>
  )
}

function Passage({ source, color }: { source: Source; color: string }) {
  const start = source.key ? source.text.indexOf(source.key) : -1
  const end = start + source.key.length
  const marked = useRef<HTMLElement>(null)

  useEffect(() => {
    marked.current?.scrollIntoView({ block: 'nearest' })
  }, [])

  return (
    <div className="card flex flex-none overflow-hidden rounded-l-sm">
      <div aria-hidden="true" style={{ backgroundColor: color }} className="spine w-4 flex-none" />
      <div className="flex min-w-0 flex-1 flex-col gap-3 px-5 py-4.5">
        <div>
          <div className="text-xl leading-tight font-bold wrap-anywhere">{source.file}</div>
          {source.chapter && <div className="mt-1 text-base font-semibold wrap-anywhere">{source.chapter}</div>}
          <div className="text-base text-soft first-letter:uppercase">{source.place}</div>
        </div>
        <p className="text-[17px] leading-normal wrap-anywhere">
          {start < 0 ? (
            source.text
          ) : (
            <>
              {source.text.slice(0, start)}
              <mark ref={marked} className="bg-mark px-0.5 text-mark-ink">
                {source.key}
              </mark>
              {source.text.slice(end)}
            </>
          )}
        </p>
      </div>
    </div>
  )
}
