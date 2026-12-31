import { useRef, useState, type DragEvent, type ReactNode } from 'react'
import { fileSize } from './text'
import { Button } from './ui'

/** A file on this computer that the user chose, but PriAI has not read yet. */
export type PickedFile = { path: string; name: string; size: number }

const SUPPORTED = ['pdf', 'txt', 'xlsx']

const LATER: Record<string, string> = {
  ppt: 'PowerPoint files',
  pptx: 'PowerPoint files',
  doc: 'Word files',
  docx: 'Word files',
  csv: 'CSV files',
  md: 'Markdown files',
  jpg: 'Pictures',
  jpeg: 'Pictures',
  png: 'Pictures',
  heic: 'Pictures',
  mp3: 'Audio files',
  m4a: 'Audio files',
  mp4: 'Videos',
  mov: 'Videos'
}

/** Why a file can't be used, or null if it can. */
function whyNot(file: PickedFile): string | null {
  const dot = file.name.lastIndexOf('.')
  const type = dot > 0 ? file.name.slice(dot + 1).toLowerCase() : ''

  if (SUPPORTED.includes(type)) return file.size === 0 ? 'This file is empty. It will be skipped.' : null
  if (type === 'xls') return 'Save this file as .xlsx in Excel first. It will be skipped.'
  if (type in LATER) return `${LATER[type]} are under construction. This one will be skipped.`
  if (!type) return 'PriAI can only use files, not folders. This one will be skipped.'
  return `.${type} files are not supported. This one will be skipped.`
}

export function usableFiles(files: PickedFile[]): PickedFile[] {
  return files.filter((file) => !whyNot(file))
}

/**
 * Lets the user choose files or drop them anywhere on a screen. Choosing the
 * same file again changes nothing.
 */
export function useFilePicker(files: PickedFile[], onChange: (files: PickedFile[]) => void) {
  const [isOver, setIsOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const add = (list: FileList) => {
    const paths = new Set(files.map((file) => file.path))
    const added = [...list]
      .map((file) => ({ path: window.priai.pathOf(file), name: file.name, size: file.size }))
      .filter((file) => file.path && !paths.has(file.path))
    if (added.length > 0) onChange([...files, ...added])
  }

  return {
    /** True while files are held over the screen. */
    isOver,
    choose: () => input.current?.click(),
    dropArea: {
      onDragOver: (event: DragEvent) => {
        event.preventDefault()
        setIsOver(true)
      },
      onDragLeave: (event: DragEvent) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setIsOver(false)
      },
      onDrop: (event: DragEvent) => {
        event.preventDefault()
        setIsOver(false)
        add(event.dataTransfer.files)
      }
    },
    /** Has to be somewhere on the screen. */
    hiddenInput: (
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept=".pdf,.txt,.xlsx"
        onChange={(event) => {
          if (event.target.files) add(event.target.files)
          // Lets the same file be chosen again after removing it.
          event.target.value = ''
        }}
      />
    ) as ReactNode
  }
}

type ListProps = {
  files: PickedFile[]
  onChange: (files: PickedFile[]) => void
  /** One for each usable file. */
  colors: string[]
}

export function PickedFiles({ files, onChange, colors }: ListProps) {
  const usable = usableFiles(files)

  return (
    <ul className="flex flex-col">
      {files.map((file) => {
        const blocked = whyNot(file)
        return (
          <li key={file.path} className="flex min-h-16 items-center gap-4 border-b border-line last:border-b-0">
            <span
              aria-hidden="true"
              style={{ backgroundColor: colors[usable.indexOf(file)] }}
              className="spine h-9.5 w-3 flex-none rounded-xs bg-line"
            />
            <span className="flex min-w-0 flex-1 flex-col py-1.5">
              <span className="font-semibold wrap-anywhere">{file.name}</span>
              {blocked && <span className="text-base text-warning">{blocked}</span>}
            </span>
            <span className="whitespace-nowrap text-soft">{fileSize(file.size)}</span>
            <Button
              size="small"
              aria-label={`Remove ${file.name}`}
              onClick={() => onChange(files.filter(({ path }) => path !== file.path))}
            >
              Remove
            </Button>
          </li>
        )
      })}
    </ul>
  )
}
