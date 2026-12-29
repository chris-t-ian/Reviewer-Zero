import { cn } from 'cn'
import { useId, type ReactNode } from 'react'
import { TermsLine } from '@/components/TermsLine'
import { TextArea } from '@/components/TextArea'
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

/** The only way in for ideas, with a note about them next to the button. */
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
      <TextArea
        id={id}
        rows={3}
        value={value}
        maxLength={app.plan.max_idea_chars}
        aria-describedby={`${id}-terms`}
        placeholder="For example: Can an attacker tell from the loss which texts a model was fine-tuned on?"
        onChange={(event) => onChange(event.target.value)}
      />
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-3">
        <Button
          type="submit"
          disabled={busy || !value.trim()}
          aria-describedby={`${id}-terms`}
          className="h-11 px-5 text-base"
        >
          {button}
        </Button>
        {children}
        {/* Beside a single button if there is room for it, otherwise below. */}
        <div className={cn('max-w-prose flex-1', children ? 'basis-full' : 'basis-72')}>
          <TermsLine id={`${id}-terms`}>
            Your idea goes to a language model. Don't enter personal or confidential data.
          </TermsLine>
        </div>
      </div>
    </form>
  )
}
