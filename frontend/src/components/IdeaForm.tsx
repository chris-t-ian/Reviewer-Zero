import { LockKeyhole } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { app } from '@/lib/app'

interface Props {
  label: string
  button: string
  value: string
  busy?: boolean
  onChange: (idea: string) => void
  onSend: () => void
  children?: ReactNode // further buttons
}

/** The only way in for ideas, with the promise about them next to the button. */
export function IdeaForm({ label, button, value, busy, onChange, onSend, children }: Props) {
  const id = useId()
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (!busy && value.trim()) onSend()
      }}
    >
      <label htmlFor={id} className="font-semibold">
        {label}
      </label>
      <textarea
        id={id}
        rows={3}
        value={value}
        maxLength={app.plan.max_idea_chars}
        aria-describedby={`${id}-note`}
        placeholder="For example: Can an attacker tell from the loss which texts a model was fine-tuned on?"
        onChange={(event) => onChange(event.target.value)}
        className="mt-2 block w-full rounded-lg border border-input bg-background p-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      />
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy || !value.trim()} className="h-11 px-5 text-base">
          {button}
        </Button>
        {children}
      </div>
      <p id={`${id}-note`} className="mt-4 flex max-w-prose gap-2 text-sm">
        <LockKeyhole className="mt-0.5 size-4 shrink-0" aria-hidden />
        Your idea goes to a language model, at providers that promise not to keep it. We do not store
        it either.
      </p>
    </form>
  )
}
