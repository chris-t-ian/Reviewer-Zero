import { useId, useRef, useState } from 'react'
import { FieldError } from '@/components/FieldError'
import { TermsLine } from '@/components/TermsLine'
import { TextArea } from '@/components/TextArea'
import { Button } from '@/components/ui/button'
import { askChat, CheckError, type ChatMessage, type CheckName, type Facts } from '@/lib/api'
import type { PageProps } from '@/lib/pages'

const NOTE: Record<CheckName, string> = {
  split:
    'The language model only gets the numbers and the verdict on this card, never your texts or the telling words. Do not paste texts here.',
  label: 'The language model gets the label and its counts.',
  plan: 'The language model gets this plan. We do not store the conversation.',
  novelty: 'The language model gets your idea and the papers above. We do not store the conversation.',
}
const GO: Record<CheckName, string> = {
  novelty: 'Has this been done?',
  plan: 'Plan an experiment',
  split: 'Check my split',
  label: 'Look up a feature label',
}
const MAX_SENT = 11

interface Turn extends ChatMessage {
  next?: CheckName
}

/** Questions about one result. It lives as long as the card and is stored nowhere. */
export function ChatPanel({ facts, go }: { facts: Facts; go: PageProps['go'] }) {
  const id = useId()
  const field = useRef<HTMLTextAreaElement>(null)
  const [open, setOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function ask() {
    const text = question.trim()
    if (!text || busy) return
    const asked: Turn[] = [...turns, { role: 'visitor', text }]
    setBusy(true)
    setError('')
    setTurns(asked)
    setQuestion('')
    try {
      const messages = asked.slice(-MAX_SENT).map(({ role, text }) => ({ role, text }))
      const { answer, next } = await askChat(facts, messages)
      setTurns([...asked, { role: 'assistant', text: answer, next: next === 'none' ? undefined : next }])
    } catch (e) {
      setTurns(turns)
      setQuestion(text)
      setError(e instanceof CheckError ? e.message : 'Something went wrong. Please try again.')
    }
    setBusy(false)
    field.current?.focus()
  }

  if (!open) {
    return (
      <div className="border-t p-5 sm:p-7">
        <Button variant="outline" className="h-11 px-4" onClick={() => setOpen(true)}>
          Ask about this result
        </Button>
      </div>
    )
  }
  return (
    <section aria-label="Questions about this result" className="border-t p-5 sm:p-7">
      <ul className="m-0 list-none space-y-3 p-0" aria-live="polite">
        {turns.map((turn, i) => (
          <li
            key={i}
            className={`w-fit max-w-prose rounded-lg px-4 py-3 whitespace-pre-line break-words ${
              turn.role === 'visitor' ? 'ml-auto bg-primary text-primary-foreground' : 'bg-muted'
            }`}
          >
            <span className="sr-only">{turn.role === 'visitor' ? 'You: ' : 'Answer: '}</span>
            {turn.text}
            {turn.next && (
              <Button
                variant="outline"
                className="mt-3 block h-11 px-4"
                onClick={() => go(turn.next as CheckName)}
              >
                {GO[turn.next]}
              </Button>
            )}
          </li>
        ))}
        {busy && <li className="text-muted-foreground">Writing an answer…</li>}
      </ul>
      <form
        className={turns.length ? 'mt-5' : ''}
        onSubmit={(event) => {
          event.preventDefault()
          void ask()
        }}
      >
        <label htmlFor={id} className="font-semibold">
          Your question about this result
        </label>
        <TextArea
          id={id}
          ref={field}
          autoFocus
          rows={2}
          maxLength={1500}
          value={question}
          aria-describedby={`${id}-terms ${id}-note`}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              void ask()
            }
          }}
        />
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-3">
          <Button
            type="submit"
            disabled={busy || !question.trim()}
            aria-describedby={`${id}-terms`}
            className="h-11 px-4"
          >
            Ask
          </Button>
          <div className="flex-1 basis-72">
            <TermsLine id={`${id}-terms`} by="asking" />
          </div>
        </div>
        <p id={`${id}-note`} className="mt-3 max-w-prose text-sm text-muted-foreground">
          {NOTE[facts.check]} Don't enter personal or confidential data. Answers can be wrong. The verdict
          on the card is what counts.
        </p>
      </form>
      {error && (
        <FieldError>
          {error}
        </FieldError>
      )}
    </section>
  )
}
