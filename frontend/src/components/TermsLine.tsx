const link = 'text-primary underline underline-offset-4'

/** Stands beside every button that starts a check or the chat. */
export function TermsLine({ id, by = 'starting' }: { id: string; by?: 'starting' | 'asking' }) {
  return (
    <p id={id} className="max-w-prose text-sm text-muted-foreground">
      By {by}, you accept the{' '}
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
