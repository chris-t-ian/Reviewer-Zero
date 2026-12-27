import { useRef, useState } from 'react'
import { CheckError, type CheckEvent, type ResultCardData, type RunCheck } from '@/lib/api'

export type Run =
  | { state: 'idle' }
  | { state: 'running'; event: CheckEvent | null; queries: string[] }
  | { state: 'failed'; message: string }
  | Done
interface Done {
  state: 'done'
  card: ResultCardData
  example: boolean
  error?: string // why the last attempt to change this result failed
}

/** One run at a time, with progress, a way to stop, and an error the visitor can read. */
export function useRun() {
  const [run, setRun] = useState<Run>({ state: 'idle' })
  const abort = useRef<AbortController | null>(null)
  const kept = useRef<Done | null>(null) // comes back if a change to it fails or is stopped

  /** True if there is a new result. With `keep`, the result on screen survives a failure. */
  async function start(check: RunCheck, { example = false, keep = false } = {}): Promise<boolean> {
    kept.current = keep && run.state === 'done' ? { ...run, error: undefined } : null
    abort.current?.abort()
    const controller = new AbortController()
    const { signal } = controller
    abort.current = controller
    let queries: string[] = []
    setRun({ state: 'running', event: null, queries })
    const show = (event: CheckEvent) => {
      if (event.type === 'alive' || signal.aborted) return
      if (event.type === 'queries') queries = event.queries
      else setRun({ state: 'running', event, queries })
    }
    try {
      const card = await check(show, signal)
      if (signal.aborted) return false
      kept.current = null
      setRun({ state: 'done', card, example })
      return true
    } catch (error) {
      if (signal.aborted) return false
      const message =
        error instanceof CheckError ? error.message : 'Something went wrong. Please try again.'
      setRun(kept.current ? { ...kept.current, error: message } : { state: 'failed', message })
      return false
    }
  }

  function stop() {
    abort.current?.abort()
    setRun(kept.current ?? { state: 'idle' })
  }
  return { run, start, stop }
}
