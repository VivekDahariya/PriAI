import { useCallback, useEffect, useState } from 'react'
import type { Model, Result } from '../../shared/types'

const ASK_EVERY = 500

export type ModelState = {
  /** Null until PriAI knows. */
  model: Model | null
  /** Why the last action did not work. */
  problem: string | null
  check: () => void
  choose: (name: string) => Promise<void>
  download: (name: string) => Promise<void>
  stop: () => Promise<void>
}

/** Follows the answer model, also while it is being downloaded. */
export function useModel(): ModelState {
  const [model, setModel] = useState<Model | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const run = useCallback(async (action: () => Promise<Result<Model>>) => {
    const result = await action()
    if (result.ok) {
      setModel(result.data)
      setProblem(null)
    } else {
      setProblem(result.problem)
    }
  }, [])

  const check = useCallback(() => {
    run(window.priai.getModel)
  }, [run])

  useEffect(check, [check])

  const isDownloading = model?.download != null

  useEffect(() => {
    if (!isDownloading) return
    const timer = window.setInterval(check, ASK_EVERY)
    return () => clearInterval(timer)
  }, [isDownloading, check])

  return {
    model,
    problem: problem ?? model?.problem ?? null,
    check,
    choose: (name) => run(() => window.priai.chooseModel(name)),
    download: (name) => run(() => window.priai.downloadModel(name)),
    stop: () => run(window.priai.stopDownload)
  }
}
