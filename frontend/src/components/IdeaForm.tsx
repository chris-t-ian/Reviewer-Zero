import { cn } from 'cn'
import { LockKeyhole } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { TextArea } from '@/components/TextArea'
import { Button } from '@/components/ui/button'
import { app } from '@/lib/app'

interface Props {
  label: string
  button: string
  value: string
  busy?: boolean
  searches?: boolean // the idea is also turned into search queries
  onChange: (idea: string) => void
  onSend: () => void
  children?: ReactNode // further buttons
}

/** The only way in for ideas, with the promise about them next to the button. */
export function IdeaForm({ label, button, value, busy, searches, onChange, onSend, children }: Props) {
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
      <TextArea
        id={id}
        rows={3}
        value={value}
        maxLength={app.plan.max_idea_chars}
        aria-describedby={`${id}-note`}
        placeholder="For example: Can an attacker tell from the loss which texts a model was fine-tuned on?"
        onChange={(event) => onChange(event.target.value)}
      />
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-3">
        <Button type="submit" disabled={busy || !value.trim()} className="h-11 px-5 text-base">
          {button}
        </Button>
        {children}
        {/* Beside a single button if there is room for it, otherwise below. */}
        <p
          id={`${id}-note`}
          className={cn('flex max-w-prose flex-1 gap-2 text-sm', children ? 'basis-full' : 'basis-72')}
        >
          <LockKeyhole className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            Your idea goes to a language model, at providers that promise not to keep it.
            {searches && ' Search queries made from it go to arXiv and OpenAlex.'} We do not store any
            of it.
          </span>
        </p>
      </div>
    </form>
  )
}
