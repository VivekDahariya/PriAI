import type { ButtonHTMLAttributes, ReactNode } from 'react'
import type { AIFile } from '../../shared/types'
import { MiniBooks } from './BookRow'

const KINDS = { light: '', blue: 'key-blue', yellow: 'key-yellow', danger: 'key-danger' }

const SIZES = {
  small: 'min-h-10 px-4 text-base',
  normal: 'min-h-12 px-5',
  large: 'min-h-14 px-7 text-lg'
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: keyof typeof KINDS
  size?: keyof typeof SIZES
}

export function Button({ kind = 'light', size = 'normal', ...props }: ButtonProps) {
  return <button type="button" {...props} className={`key flex-none ${KINDS[kind]} ${SIZES[size]}`} />
}

type PageProps = {
  title: string
  /** The way out, on the left. */
  back: ReactNode
  /** The books of the AI that the page is about. */
  ai?: { name: string; files: AIFile[] }
  actions?: ReactNode
  sidebar?: ReactNode
  /** The page fills the window, and its parts scroll by themselves. */
  isFixed?: boolean
  children: ReactNode
}

/** Every screen but home: a dark ceiling, and the content under it. */
export function Page({ title, back, ai, actions, sidebar, isFixed = false, children }: PageProps) {
  return (
    <div className="flex h-screen flex-col">
      <header className="on-wall z-10 flex flex-none flex-wrap items-end justify-between gap-x-6 border-b-12 border-lip bg-wall px-10 pt-4.5 shadow-[0_6px_12px_rgb(10_18_45/0.28)]">
        <div className="flex min-w-0 items-end gap-6">
          <div className="pb-4.5">{back}</div>
          {ai && ai.files.length > 0 && <MiniBooks aiName={ai.name} files={ai.files} />}
          <h1 className="line-clamp-2 self-center pb-4.5 text-[30px] leading-tight font-bold tracking-[-0.015em] text-white wrap-anywhere">
            {title}
          </h1>
        </div>
        {actions && <div className="flex flex-wrap items-center gap-3 pb-4.5">{actions}</div>}
      </header>
      <div className="flex min-h-0 flex-1">
        {sidebar}
        <div className={`min-w-0 flex-1 ${isFixed ? 'flex flex-col' : 'overflow-y-auto'}`}>{children}</div>
      </div>
    </div>
  )
}
