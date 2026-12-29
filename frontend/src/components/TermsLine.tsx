import type { ReactNode } from 'react'

const link = 'text-primary underline underline-offset-4'

interface Props {
  id: string
  by?: 'starting' | 'asking'
  children?: ReactNode // what happens to the input, in front of the terms
}

/** Stands beside every button that starts a check or the chat. */
export function TermsLine({ id, by = 'starting', children }: Props) {
  return (
    <p id={id} className="text-sm text-muted-foreground">
      {children} By {by}, you accept the{' '}
      <a href="#/terms" className={link}>
        terms of use
      </a>
      . The{' '}
      <a href="#/privacy" className={link}>
        privacy notice
      </a>{' '}
      explains how we handle data.
    </p>
  )
}
