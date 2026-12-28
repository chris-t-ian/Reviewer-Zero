import { CircleAlert } from 'lucide-react'
import { useEffect, useRef } from 'react'

interface Props {
  children: string
  takeFocus?: boolean // for errors that replace what had the keyboard focus
}

export function ErrorNote({ children, takeFocus }: Props) {
  const note = useRef<HTMLParagraphElement>(null)
  useEffect(() => {
    if (takeFocus) note.current?.focus()
  }, [children, takeFocus])
  return (
    <p
      ref={note}
      tabIndex={-1}
      role="alert"
      className="flex gap-2 rounded-lg border border-destructive p-4 font-medium outline-none"
    >
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-destructive" aria-hidden />
      <span>{children}</span>
    </p>
  )
}
