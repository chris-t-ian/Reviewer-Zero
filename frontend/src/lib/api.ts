export type Status = 'ok' | 'warning' | 'fail' | 'unsure'

export interface TellingWord {
  word: string
  members: number
  nonmembers: number
}

export interface Snippet {
  strength: number
  before: string
  token: string
  after: string
  hit: boolean
}

export type Evidence =
  | { kind: 'shuffles'; real: number; as_high: number; shuffled: number[] }
  | { kind: 'words'; words: TellingWord[] }
  | { kind: 'snippets'; word: string; snippets: Snippet[] }

export interface LabelEntry {
  id: number
  label: string
  word: string
  status: Status
}

/** Mirrors backend/reviewer_zero/core/cards.py */
export interface ResultCardData {
  check: 'split' | 'label' | 'plan' | 'novelty'
  status: Status
  verdict: string
  detail: string
  numbers: { label: string; value: string; note: string | null }[]
  evidence: Evidence[]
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

async function refusal(response: Response, fallback: string): Promise<CheckError> {
  const body = (await response.json().catch(() => null)) as { detail?: unknown } | null
  return new CheckError(typeof body?.detail === 'string' ? body.detail : fallback)
}

async function json<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new CheckError('The server could not be reached. Check your connection and try again.')
  }
  if (!response.ok) throw await refusal(response, 'Something went wrong. Please try again.')
  return (await response.json()) as T
}

const post = <T>(url: string, body: unknown) =>
  json<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const getLabels = () => json<LabelEntry[]>('/api/labels')
export const getLabel = (id: number, auto: boolean, signal: AbortSignal) =>
  json<ResultCardData>(`/api/labels/${id}?auto=${auto}`, { signal })
export const sendFeedback = (check: ResultCardData['check'], useful: boolean) =>
  post<{ id: string }>('/api/feedback', { check, useful })
export const sendComment = (id: string, comment: string) =>
  post<unknown>(`/api/feedback/${id}/comment`, { comment })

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
  if (!response.ok) throw await refusal(response, 'The server did not accept the file.')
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
