import { useState, type FormEvent } from 'react'
import type { Build, Details } from '../../shared/types'
import { toBooks } from './books'
import { BookRow } from './BookRow'
import { DetailFields } from './fields'
import { PickedFiles, usableFiles, useFilePicker, type PickedFile } from './picked'
import { Bay } from './Shelf'
import { count } from './text'
import { Button, Page } from './ui'

export type Draft = Details & { files: PickedFile[] }

export const EMPTY_DRAFT: Draft = { name: '', subject: '', description: '', files: [] }

type Props = {
  draft: Draft
  onChange: (draft: Draft) => void
  /** Why the last build did not work. */
  problem: string | null
  onCancel: () => void
  onStarted: (build: Build) => void
}

export function NewAIForm({ draft, onChange, problem, onCancel, onStarted }: Props) {
  const [starting, setStarting] = useState(false)
  const [startProblem, setStartProblem] = useState<string | null>(null)

  const change = (part: Partial<Draft>) => {
    // The user may just be fixing what the message is about.
    setStartProblem(null)
    onChange({ ...draft, ...part })
  }

  const picker = useFilePicker(draft.files, (files) => change({ files }))
  const usable = usableFiles(draft.files)
  const shownProblem = startProblem ?? problem

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (starting) return
    if (usable.length === 0) {
      setStartProblem('Add at least one PDF, text or Excel file to build this AI.')
      return
    }
    setStarting(true)
    setStartProblem(null)
    const result = await window.priai.startBuild({
      name: draft.name,
      subject: draft.subject,
      description: draft.description,
      paths: usable.map((file) => file.path)
    })
    setStarting(false)
    if (result.ok) onStarted(result.data)
    else setStartProblem(result.problem)
  }

  return (
    <div {...picker.dropArea}>
      <Page title="Build new AI" back={<Button onClick={onCancel}>Cancel</Button>}>
        <main className="mx-auto flex min-h-full max-w-[1360px] px-10 py-8">
          <form onSubmit={submit} className="flex flex-1 flex-wrap items-stretch gap-7">
            <div
              className={`card flex min-w-0 flex-[1_1_320px] flex-col gap-5 p-6 pb-7 ${draft.files.length > 0 ? 'self-start' : ''}`}
            >
              <DetailFields details={draft} onChange={change} isNew />
            </div>

            <div className="flex min-w-0 flex-[2_1_520px] flex-col gap-6">
              <div className="flex flex-1 flex-col">
                <Bay fills>
                  {usable.length > 0 && !picker.isOver ? (
                    <BookRow aiName={draft.name} files={usable} />
                  ) : (
                    <span
                      className={`flex h-full flex-col items-center justify-center gap-5 px-5 text-center text-white ${picker.isOver ? 'bg-button/40' : ''}`}
                    >
                      <span>
                        <span className="block text-[28px] leading-tight font-bold">
                          {picker.isOver ? 'Let go to put them on the shelf' : 'Drop files on this shelf'}
                        </span>
                        <span className="text-white/80">PDF, text or Excel (.pdf, .txt, .xlsx)</span>
                      </span>
                      {!picker.isOver && (
                        <Button kind="yellow" size="large" onClick={picker.choose}>
                          Choose files
                        </Button>
                      )}
                    </span>
                  )}
                </Bay>
                {picker.hiddenInput}
              </div>

              {draft.files.length > 0 && (
                <div className="card px-6 py-2">
                  <PickedFiles
                    files={draft.files}
                    onChange={(files) => change({ files })}
                    colors={toBooks(draft.name, usable).map((book) => book.color)}
                  />
                </div>
              )}

              {shownProblem && (
                <div role="alert">
                  <p className="font-semibold">The AI could not be built</p>
                  <p className="wrap-anywhere text-warning">{shownProblem}</p>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-end gap-5">
                <span className="text-soft">
                  {usable.length > 0 && `${count(usable.length, 'file')} will be used`}
                </span>
                {usable.length > 0 && (
                  <Button size="large" onClick={picker.choose}>
                    Choose more files
                  </Button>
                )}
                <Button type="submit" kind="blue" size="large" disabled={starting}>
                  Build AI
                </Button>
              </div>
            </div>
          </form>
        </main>
      </Page>
    </div>
  )
}
