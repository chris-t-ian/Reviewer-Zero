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
      className="rounded-lg bg-fail-soft p-4 font-medium text-fail outline-none"
    >
      {children}
    </p>
  )
}
