import { useState, type FormEvent, type ReactNode } from 'react'
import type { AI, Build, KnownFile, Result } from '../../shared/types'
import { toBooks } from './books'
import { DetailFields } from './fields'
import { PickedFiles, usableFiles, useFilePicker, type PickedFile } from './picked'
import { count, day, fileSize } from './text'
import { Button, Page } from './ui'

type Props = {
  ai: AI
  /** Files that were chosen, but not added yet. */
  picked: PickedFile[]
  onPicked: (files: PickedFile[]) => void
  /** Why the last build of this AI did not work. */
  problem: string | null
  sidebar: ReactNode
  /** Where the user came from. */
  back: string
  onBack: () => void
  onChanged: (ai: AI) => void
  onDeleted: () => void
  onStarted: (build: Build) => void
}

export function Files(props: Props) {
  const { ai, picked, onPicked, onBack, onChanged, onDeleted, onStarted } = props
  const [isBusy, setIsBusy] = useState(false)
  const [newProblem, setNewProblem] = useState<string | null>(null)
  const problem = newProblem ?? props.problem

  const files = ai.files ?? []
  const usable = usableFiles(picked)
  const books = toBooks(ai.name, [...files, ...usable])
  const picker = useFilePicker(picked, (chosen) => {
    setNewProblem(null)
    onPicked(chosen)
  })

  /** Runs one change at a time, and shows why it did not work. */
  async function change<T>(action: () => Promise<Result<T>>, onDone: (data: T) => void) {
    if (isBusy) return
    setIsBusy(true)
    setNewProblem(null)
    const result = await action()
    setIsBusy(false)
    if (result.ok) onDone(result.data)
    else setNewProblem(result.problem)
  }

  const remove = (file: KnownFile) => {
    const question =
      `Remove ${file.name} from ${ai.name}?\n\n` +
      `${ai.name} forgets what is in it. Your own file stays on your Mac, and earlier answers stay in the chat.`
    if (window.confirm(question)) change(() => window.priai.removeFile(ai.id, file.id), onChanged)
  }

  const deleteAI = () => {
    const question =
      `Delete ${ai.name}?\n\n` +
      "This also deletes its questions and answers, and can't be undone. Your own files stay on your Mac."
    if (window.confirm(question)) change(() => window.priai.deleteAI(ai.id), onDeleted)
  }

  return (
    <div {...(ai.files ? picker.dropArea : {})}>
      <Page
        title={ai.name}
        ai={{ name: ai.name, files }}
        back={<Button onClick={onBack}>{props.back}</Button>}
        actions={
          ai.files && (
            <Button kind="yellow" onClick={picker.choose}>
              Add files
            </Button>
          )
        }
        sidebar={props.sidebar}
      >
        <main className="mx-auto flex max-w-[1240px] flex-col gap-7 px-9 py-8">
          {ai.files ? (
            <p className="text-[19px] font-semibold">
              {count(files.length, 'file')}, last built {day(ai.created_at)}
            </p>
          ) : (
            <p className="text-[19px] text-warning">
              The saved data of this AI can't be read. Delete it and build it again from its files.
            </p>
          )}

          {problem && (
            <p role="alert" className="wrap-anywhere text-warning">
              {problem}
            </p>
          )}

          {!ai.files && (
            <div>
              <DeleteButton onClick={deleteAI} disabled={isBusy} />
            </div>
          )}

          {ai.files && (
            <div className="flex flex-wrap items-start gap-7">
              <div className="flex min-w-0 flex-[1.7_1_520px] flex-col gap-7">
                {(picked.length > 0 || picker.isOver) && (
                  <section
                    className={`flex flex-col gap-4 rounded-[14px] border-2 border-blue px-6 pt-5 pb-6 ${picker.isOver ? 'bg-drop-over' : 'border-dashed bg-drop'}`}
                  >
                    <h2 className="text-xl font-bold">
                      {picker.isOver ? `Drop files here to add them to ${ai.name}` : 'New files'}
                    </h2>
                    {picked.length > 0 && (
                      <>
                        <PickedFiles
                          files={picked}
                          onChange={onPicked}
                          colors={books.slice(files.length).map((book) => book.color)}
                        />
                        <div className="flex flex-wrap items-center justify-end gap-3">
                          <Button onClick={() => onPicked([])}>Cancel</Button>
                          <Button
                            kind="blue"
                            disabled={isBusy || usable.length === 0}
                            onClick={() =>
                              change(() => window.priai.addFiles(ai.id, usable.map((file) => file.path)), onStarted)
                            }
                          >
                            {usable.length === 0 ? 'Add files' : `Add ${count(usable.length, 'file')}`}
                          </Button>
                        </div>
                      </>
                    )}
                  </section>
                )}

                <FileTable files={files} colors={books.map((book) => book.color)} onRemove={remove} isBusy={isBusy} />

                <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
                  <Button
                    disabled={isBusy}
                    onClick={() => change(() => window.priai.buildAgain(ai.id), onStarted)}
                  >
                    Build again
                  </Button>
                  <p className="flex-[1_1_260px] text-soft">
                    Reads every file again.{' '}
                    {files.every((file) => file.original)
                      ? 'Do this after you change a file on your Mac.'
                      : 'If you changed a file on your Mac, remove it here and add the new one.'}
                  </p>
                </div>
              </div>

              <DetailsForm key={ai.id} ai={ai} isBusy={isBusy} change={change} onChanged={onChanged} onDelete={deleteAI} />
            </div>
          )}
        </main>
      </Page>
      {picker.hiddenInput}
    </div>
  )
}

type TableProps = {
  files: KnownFile[]
  colors: string[]
  onRemove: (file: KnownFile) => void
  isBusy: boolean
}

function FileTable({ files, colors, onRemove, isBusy }: TableProps) {
  const heading = 'border-b-2 border-ink pr-3 pb-2.5 font-medium text-soft'
  const cell = 'border-b border-line py-3 pr-3 in-[tr:last-child]:border-b-0'

  return (
    <div className="card overflow-x-auto px-6 pt-3 pb-2">
      <table className="w-full min-w-110 border-separate border-spacing-0 text-left">
        <thead>
          <tr>
            <th scope="col" className={`${heading} w-[50%]`}>
              File
            </th>
            <th scope="col" className={heading}>
              Size
            </th>
            <th scope="col" className={heading}>
              Added
            </th>
            <th scope="col" className="border-b-2 border-ink">
              <span className="sr-only">Remove</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {files.map((file, i) => (
            <tr key={file.id}>
              <th scope="row" className={`${cell} font-semibold`}>
                <span className="flex items-center gap-3.5">
                  <span
                    aria-hidden="true"
                    style={{ backgroundColor: colors[i] }}
                    className="spine h-9.5 w-3 flex-none rounded-xs"
                  />
                  <span className="wrap-anywhere">{file.name}</span>
                </span>
              </th>
              <td className={`${cell} whitespace-nowrap`}>{file.size === null ? '–' : fileSize(file.size)}</td>
              <td className={`${cell} whitespace-nowrap first-letter:uppercase`}>
                {file.added ? day(file.added).replace(/^on /, '') : '–'}
              </td>
              <td className={`${cell} pr-0 text-right`}>
                <Button size="small" aria-label={`Remove ${file.name}`} disabled={isBusy} onClick={() => onRemove(file)}>
                  Remove
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

type FormProps = {
  ai: AI
  isBusy: boolean
  change: <T>(action: () => Promise<Result<T>>, onDone: (data: T) => void) => Promise<void>
  onChanged: (ai: AI) => void
  onDelete: () => void
}

function DetailsForm({ ai, isBusy, change, onChanged, onDelete }: FormProps) {
  const saved = { name: ai.name, subject: ai.subject ?? '', description: ai.description ?? '' }
  const [details, setDetails] = useState(saved)
  const [isSaved, setIsSaved] = useState(false)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    change(
      () => window.priai.changeDetails(ai.id, details),
      (changed) => {
        setDetails({
          name: changed.name,
          subject: changed.subject ?? '',
          description: changed.description ?? ''
        })
        setIsSaved(true)
        onChanged(changed)
      }
    )
  }

  return (
    <form onSubmit={submit} className="card flex min-w-0 flex-[1_1_320px] flex-col gap-5 p-6 pb-7">
      <h2 className="text-[22px] leading-tight font-bold">Details</h2>
      <DetailFields
        details={details}
        onChange={(part) => {
          setIsSaved(false)
          setDetails({ ...details, ...part })
        }}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <Button type="submit" kind="blue" disabled={isBusy}>
            Save changes
          </Button>
          <span role="status" className="font-semibold text-good">
            {isSaved && 'Saved'}
          </span>
        </div>
        <DeleteButton onClick={onDelete} disabled={isBusy} />
      </div>
    </form>
  )
}

function DeleteButton(props: { onClick: () => void; disabled: boolean }) {
  return (
    <Button kind="danger" {...props}>
      Delete this AI
    </Button>
  )
}
