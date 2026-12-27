export type Status = 'ok' | 'warning' | 'fail' | 'unsure'

/** Mirrors backend/reviewer_zero/core/cards.py */
export interface ResultCardData {
  check: 'split' | 'label' | 'plan' | 'novelty'
  status: Status
  verdict: string
  detail: string
  numbers: { label: string; value: string; note: string | null }[]
  evidence: { kind: 'shuffles'; real: number; as_high: number; shuffled: number[] }[]
  warnings: string[]
  next_step: { title: string; text: string }
  copy_text: string | null
}

export type CheckEvent =
  | { type: 'queued'; ahead: number }
  | { type: 'step'; id: string; name?: string; state: 'running' | 'done' }
  | { type: 'progress'; id: string; done: number; total: number }
  | { type: 'alive' }
  | { type: 'error'; message: string }
  | { type: 'result'; card: ResultCardData }

/** An error whose message is written for the visitor. */
export class CheckError extends Error {}

const LOST = 'The connection was lost before the result arrived. Please try again.'

/** Runs one check and reports its progress. Resolves with the result card. */
export async function runSplitCheck(
  file: Blob,
  columns: { text: string; member: string },
  onEvent: (event: CheckEvent) => void,
  signal: AbortSignal,
): Promise<ResultCardData> {
  let response: Response
  try {
    response = await fetch('/api/split', {
      method: 'POST',
      body: file,
      signal,
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Text-Column': encodeURIComponent(columns.text),
        'X-Member-Column': encodeURIComponent(columns.member),
      },
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new CheckError('The upload did not go through. Check your connection and try again.')
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null
    throw new CheckError(
      typeof body?.detail === 'string' ? body.detail : 'The server did not accept the file.',
    )
  }
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read().catch((error) => {
      if (signal.aborted) throw error
      throw new CheckError(LOST)
    })
    if (done) throw new CheckError(LOST)
    buffer += value
    const lines = buffer.split('\n')
    buffer = lines.pop()!
    for (const line of lines) {
      const event = JSON.parse(line) as CheckEvent
      if (event.type === 'error') throw new CheckError(event.message)
      if (event.type === 'result') return event.card
      onEvent(event)
    }
  }
}
