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

/** Mirrors backend/reviewer_zero/checks/plan/model.py */
export interface Plan {
  question: string
  rationale: string
  data: { name: string; what: string }
  groups: { name: string; role: 'tested' | 'baseline'; what: string }[]
  metric: { name: string; better: 'higher' | 'lower' }
  seeds: number | null
  sample_size: { n: number | null; unit: string }
  expected_outcome: string
  falsified_if: string
  threats_to_validity: string[]
}

export interface PlanCheck {
  name: string
  status: 'ok' | 'warning' | 'fail'
  message: string
}

export interface ComparedPaper {
  title: string
  year: number | null
  authors: string
  url: string
  title_withheld: boolean
  full_text: boolean
  points: { name: string; same: boolean; text: string }[]
  open: string
  quotes: { section: string; text: string }[]
}

export type CheckName = 'split' | 'label' | 'plan' | 'novelty'

/** What the chat may know about a result. For a split these are numbers only. */
export type Facts =
  | { check: 'split'; status: Status; auc: string; p: string; members: number; nonmembers: number }
  | { check: 'label'; feature: number }
  | { check: 'plan'; plan: Plan }
  | { check: 'novelty'; status: Status; idea: string; papers: ComparedPaper[] }

export interface ChatMessage {
  role: 'visitor' | 'assistant'
  text: string
}

export type Evidence =
  | { kind: 'shuffles'; real: number; as_high: number; shuffled: number[] }
  | { kind: 'words'; words: TellingWord[] }
  | { kind: 'snippets'; word: string; snippets: Snippet[] }
  | { kind: 'plan'; plan: Plan; checks: PlanCheck[] }
  | { kind: 'papers'; papers: ComparedPaper[] }
  | { kind: 'queries'; queries: string[] }

export interface LabelEntry {
  id: number
  label: string
  word: string
  status: Status
}

/** Mirrors backend/reviewer_zero/core/cards.py */
export interface ResultCardData {
  check: CheckName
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
  | { type: 'queries'; queries: string[] }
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
/** Who runs the app. null: not entered yet. */
export interface Operator {
  name: string | null
  address: string | null
  email: string | null
}
export const getOperator = () => json<Operator>('/api/operator')
export const sendFeedback = (check: ResultCardData['check'], useful: boolean) =>
  post<{ id: string }>('/api/feedback', { check, useful })
export const sendComment = (id: string, comment: string) =>
  post<unknown>('/api/feedback/comment', { id, comment })

const LOST = 'The connection was lost before the result arrived. Please try again.'

/** Starts a check and reports its progress. Resolves with the result card. */
export type RunCheck = (
  onEvent: (event: CheckEvent) => void,
  signal: AbortSignal,
) => Promise<ResultCardData>

export const splitCheck =
  (file: Blob, columns: { text: string; member: string }): RunCheck =>
  (onEvent, signal) =>
    stream('/api/split', onEvent, signal, {
      body: file,
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Text-Column': encodeURIComponent(columns.text),
        'X-Member-Column': encodeURIComponent(columns.member),
      },
    })

/** `change` and `previous` go together. The server keeps nothing, so the page sends the plan back. */
export const planCheck =
  (request: { idea: string; change?: string; previous?: Plan }): RunCheck =>
  (onEvent, signal) =>
    stream('/api/plan', onEvent, signal, {
      body: JSON.stringify(request),
      headers: { 'Content-Type': 'application/json' },
    })

/** With `queries`, the search uses them instead of writing its own. */
export const noveltyCheck =
  (request: { idea: string; queries?: string[] }): RunCheck =>
  (onEvent, signal) =>
    stream('/api/novelty', onEvent, signal, {
      body: JSON.stringify(request),
      headers: { 'Content-Type': 'application/json' },
    })

export const recorded = (name: 'plan' | 'novelty') => () =>
  json<ResultCardData>(`/examples/${name}.json`)

export const pickCheck = (text: string) =>
  post<{ check: CheckName; word: string }>('/api/route', { text })
export const askChat = (about: Facts, messages: ChatMessage[]) =>
  post<{ answer: string; next: CheckName | 'none' }>('/api/chat', { about, messages })

async function stream(
  url: string,
  onEvent: (event: CheckEvent) => void,
  signal: AbortSignal,
  init: RequestInit,
): Promise<ResultCardData> {
  let response: Response
  try {
    response = await fetch(url, { ...init, method: 'POST', signal })
  } catch (error) {
    if (signal.aborted) throw error
    throw new CheckError('Nothing was sent. Check your connection and try again.')
  }
  if (!response.ok) throw await refusal(response, 'Something went wrong. Please try again.')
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
