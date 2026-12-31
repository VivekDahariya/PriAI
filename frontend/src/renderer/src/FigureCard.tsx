import { useEffect, useRef, useState } from 'react'
import type { Figure } from '../../shared/types'
import { withoutType } from './text'
import { Button } from './ui'

/** A picture from a file. Nothing at all if the file was removed since. */
export function FigureCard({ aiId, figure }: { aiId: string; figure: Figure }) {
  const [picture, setPicture] = useState<string | null>(null)
  const [isGone, setIsGone] = useState(false)
  const large = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    let active = true
    window.priai.getFigure(aiId, figure).then((result) => {
      if (!active) return
      if (result.ok) setPicture(result.data)
      else setIsGone(true)
    })
    return () => {
      active = false
    }
  }, [])

  if (isGone) return null

  const [left, top, right, bottom] = figure.box
  const place = `${withoutType(figure.file)}, page ${figure.page}`

  return (
    <figure className="card flex min-w-70 flex-1 flex-col overflow-hidden">
      {/* White in dark mode too, like the paper it was drawn for. */}
      <button
        type="button"
        aria-label={`Show larger: ${figure.caption}`}
        onClick={() => large.current?.showModal()}
        className="flex cursor-zoom-in justify-center bg-white p-4 focus-visible:-outline-offset-3"
      >
        {/* The space is there before the picture, so the answer does not jump. */}
        <span style={{ aspectRatio: (right - left) / (bottom - top) }} className="block max-h-80 w-full">
          {picture && <img src={picture} alt="" className="size-full object-contain" />}
        </span>
      </button>
      <figcaption className="border-t border-line px-5 py-3.5 text-base leading-snug wrap-anywhere">
        <span className="line-clamp-4">{figure.caption}</span>
        <span className="mt-1 block text-soft">{place}</span>
      </figcaption>

      <dialog
        ref={large}
        aria-label={figure.caption}
        // A click next to the picture lands on the dialog itself.
        onClick={(event) => event.target === event.currentTarget && large.current?.close()}
        className="card m-auto max-h-[92vh] max-w-[92vw] overflow-hidden p-0 text-ink backdrop:bg-black/60"
      >
        <div className="flex max-h-[92vh] flex-col">
          <div className="flex min-h-0 flex-1 justify-center bg-white p-5">
            <img src={picture ?? undefined} alt="" className="min-h-0 w-250 max-w-full object-contain" />
          </div>
          <div className="flex items-center gap-6 border-t border-line p-5">
            <p className="line-clamp-3 min-w-0 flex-1 text-lg leading-snug wrap-anywhere">
              {figure.caption} <span className="text-soft">{place}</span>
            </p>
            <Button onClick={() => large.current?.close()}>Close</Button>
          </div>
        </div>
      </dialog>
    </figure>
  )
}
