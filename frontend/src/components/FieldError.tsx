import { CircleAlert } from 'lucide-react'
import type { ReactNode } from 'react'

/** A short error next to the field or button it is about. */
export function FieldError({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="mt-2 flex gap-2 text-sm font-medium text-destructive">
      <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  )
}
