import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { IdeaForm } from '@/components/IdeaForm'
import { PreviewTag } from '@/components/PreviewTag'
import { CheckError, pickCheck } from '@/lib/api'
import { app } from '@/lib/app'
import { CHECKS, INFO, type PageName, type PageProps } from '@/lib/pages'

const EXAMPLES: Record<PageName, { text: string; action: string }> = {
  novelty: {
    text: 'A verdict with checked quotes from the closest papers, or an honest “not sure”.',
    action: 'See an example search',
  },
  plan: {
    text: 'An experiment plan with baselines, automatic checks and the result that would prove you wrong.',
    action: 'See an example plan',
  },
  split: {
    text: 'Can text alone tell your members from your non-members? Then your attack score means little.',
    action: 'Check a published split',
  },
  label: {
    text: 'What a GPT-2 feature is said to fire on, and the text it really fired on.',
    action: 'See a wrong label',
  },
}

export function HomePage({ go }: Pick<PageProps, 'go'>) {
  const [idea, setIdea] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function send() {
    setBusy(true)
    setError('')
    try {
      const { check, word } = await pickCheck(idea)
      // The visitor may have opened another page in the meantime. Do not pull them away.
      if ([...CHECKS, ...INFO].some((p) => window.location.hash === `#/${p.page}`)) return
      if (check === 'label') go('label', { word })
      else go(check, check === 'split' ? undefined : { idea })
    } catch (e) {
      setError(e instanceof CheckError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h1 className="mb-4 font-heading text-4xl leading-[1.05] text-balance sm:text-6xl">
        {app.headline}
      </h1>
      <p className="mb-12 text-lg text-muted-foreground sm:mb-16 sm:text-xl">{app.subheading}</p>
      <IdeaForm
        label="What do you want to find out?"
        button="Start"
        value={idea}
        busy={busy}
        onChange={setIdea}
        onSend={send}
      />
      {error && (
        <div className="mt-4">
          <ErrorNote>{`${error} You can also open a check from the menu at the top right.`}</ErrorNote>
        </div>
      )}
      <p role="status" className="mt-3 text-sm">
        {busy && 'Choosing the right check…'}
      </p>
      <h2 className="mt-10 mb-4 font-semibold">Or try an example</h2>
      <ul className="m-0 grid list-none gap-4 p-0 sm:grid-cols-2">
        {CHECKS.map(({ page, title, preview }) => (
          <li key={page}>
            <button
              type="button"
              onClick={() => go(page, { example: true })}
              className="flex h-full w-full cursor-pointer flex-col rounded-lg border p-5 text-left outline-none hover:border-primary focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="font-heading text-xl leading-tight">
                {title}
                {preview && <PreviewTag />}
              </span>
              <span className="mt-2 mb-4 text-sm text-muted-foreground">{EXAMPLES[page].text}</span>
              <span className="mt-auto flex items-center gap-1.5 text-sm font-semibold text-primary">
                {EXAMPLES[page].action} <ArrowRight className="size-4" aria-hidden />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}
