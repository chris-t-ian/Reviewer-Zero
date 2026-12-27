import { useRef, useState } from 'react'
import { CheckError, type CheckEvent, type ResultCardData, type RunCheck } from '@/lib/api'

export type Run =
  | { state: 'idle' }
  | { state: 'running'; event: CheckEvent | null }
  | { state: 'failed'; message: string }
  | { state: 'done'; card: ResultCardData; example: boolean }

/** One run at a time, with progress, a way to stop, and an error the visitor can read. */
export function useRun() {
  const [run, setRun] = useState<Run>({ state: 'idle' })
  const abort = useRef<AbortController | null>(null)

  async function start(check: RunCheck, example = false) {
    abort.current?.abort()
    const controller = new AbortController()
    const { signal } = controller
    abort.current = controller
    setRun({ state: 'running', event: null })
    const show = (event: CheckEvent) => {
      if (event.type !== 'alive' && !signal.aborted) setRun({ state: 'running', event })
    }
    try {
      const card = await check(show, signal)
      if (!signal.aborted) setRun({ state: 'done', card, example })
    } catch (error) {
      if (signal.aborted) return
      const message =
        error instanceof CheckError ? error.message : 'Something went wrong. Please try again.'
      setRun({ state: 'failed', message })
    }
  }

  function stop() {
    abort.current?.abort()
    setRun({ state: 'idle' })
  }
  return { run, start, stop }
}
