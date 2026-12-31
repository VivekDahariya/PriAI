import type { ReactNode } from 'react'
import type { AI, AIFile, Build } from '../../shared/types'
import { MiniBooks } from './BookRow'
import { buildLine } from './Shelf'
import { count } from './text'
import { Button } from './ui'

type Props = {
  ais: AI[]
  build: Build | null
  /** The one that is open. */
  current: string
  onOpen: (ai: AI) => void
  onOpenBuild: () => void
  onNew: () => void
  onSettings: () => void
}

/** All AIs next to the open one. Hidden in a narrow window. */
export function Sidebar({ ais, build, current, onOpen, onOpenBuild, onNew, onSettings }: Props) {
  return (
    <nav
      aria-label="Your AIs"
      className="hidden w-68 flex-none flex-col border-r border-line bg-side min-[1100px]:flex"
    >
      <ul className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto px-3.5 py-4">
        {build && (
          <Row name={build.name} files={build.files} onClick={onOpenBuild}>
            <span className="font-semibold text-blue">{buildLine(build)}</span>
          </Row>
        )}
        {ais.map((ai) => (
          <Row
            key={ai.id}
            name={ai.name}
            files={ai.files ?? []}
            isCurrent={ai.id === current}
            onClick={() => onOpen(ai)}
          >
            {ai.files ? count(ai.files.length, 'file') : "Can't be read"}
          </Row>
        ))}
      </ul>
      <div className="flex flex-none flex-col gap-4 border-t border-line px-3.5 pt-4 pb-5">
        {build?.state !== 'building' && (
          <Button kind="blue" onClick={onNew}>
            Build new AI
          </Button>
        )}
        <Button onClick={onSettings}>Settings</Button>
      </div>
    </nav>
  )
}

type RowProps = {
  name: string
  files: AIFile[]
  isCurrent?: boolean
  onClick: () => void
  children: ReactNode
}

function Row({ name, files, isCurrent = false, onClick, children }: RowProps) {
  return (
    <li>
      <button
        type="button"
        aria-current={isCurrent ? 'page' : undefined}
        onClick={onClick}
        className={`flex min-h-15 w-full cursor-pointer items-center gap-3 rounded-[10px] px-3 py-1.5 text-left ${isCurrent ? 'bg-key-top shadow-[0_1px_3px_rgb(10_18_45/0.28)]' : 'hover:bg-drop-over'}`}
      >
        <MiniBooks small aiName={name} files={files} />
        <span className="min-w-0 leading-tight">
          <span className="line-clamp-2 font-semibold wrap-anywhere">{name}</span>
          <span className="text-base text-soft">{children}</span>
        </span>
      </button>
    </li>
  )
}
