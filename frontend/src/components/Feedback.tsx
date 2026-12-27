import { ThumbsDown, ThumbsUp } from 'lucide-react'
import { useId, useState } from 'react'
import { Button } from '@/components/ui/button'
import { CheckError, sendComment, sendFeedback, type ResultCardData } from '@/lib/api'
import { app } from '@/lib/app'

type State =
  | { step: 'ask' }
  | { step: 'comment'; id: string }
  | { step: 'thanks' }

/** The answer is stored at once; the comment is an optional second step. */
export function Feedback({ check }: { check: ResultCardData['check'] }) {
  const id = useId()
  const [state, setState] = useState<State>({ step: 'ask' })
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function send(action: () => Promise<State>) {
    setBusy(true)
    setError('')
    try {
      setState(await action())
    } catch (e) {
      setError(e instanceof CheckError ? e.message : 'This was not saved. Please try again.')
    }
    setBusy(false)
  }
  const answer = (useful: boolean) =>
    send(async () => ({ step: 'comment', id: (await sendFeedback(check, useful)).id }))

  return (
    <div className="border-t p-5 sm:p-7">
      {state.step === 'ask' && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="font-semibold">Was this useful?</p>
          <Button variant="outline" disabled={busy} onClick={() => answer(true)} className="h-11 px-4">
            <ThumbsUp aria-hidden /> Yes
          </Button>
          <Button variant="outline" disabled={busy} onClick={() => answer(false)} className="h-11 px-4">
            <ThumbsDown aria-hidden /> No
          </Button>
        </div>
      )}
      {state.step === 'comment' && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            void send(async () => {
              await sendComment(state.id, comment)
              return { step: 'thanks' }
            })
          }}
        >
          <label htmlFor={id} className="font-semibold">
            Thank you. What should we change? (optional)
          </label>
          <textarea
            id={id}
            autoFocus
            rows={3}
            value={comment}
            maxLength={app.feedback.max_comment_chars}
            aria-describedby={`${id}-note`}
            onChange={(event) => setComment(event.target.value)}
            className="mt-2 block w-full rounded-lg border border-input bg-background p-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
          <p id={`${id}-note`} className="mt-1 text-sm text-muted-foreground">
            We store this comment, so leave out your texts, ideas and name.
          </p>
          <Button type="submit" disabled={busy || !comment.trim()} className="mt-3 h-11 px-4">
            Send comment
          </Button>
        </form>
      )}
      <p role="status">{state.step === 'thanks' && 'Thank you, your comment was sent.'}</p>
      {error && (
        <p role="alert" className="mt-2 text-sm font-medium text-fail">
          {error}
        </p>
      )}
    </div>
  )
}
