import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { IdeaForm } from '@/components/IdeaForm'
import { app } from '@/lib/app'
import type { PageName, PageProps } from '@/lib/pages'

const EXAMPLES: { page: PageName; title: string; text: string; action: string }[] = [
  {
    page: 'plan',
    title: 'How would I test this?',
    text: 'An experiment plan with baselines, automatic checks and the result that would prove you wrong.',
    action: 'See an example plan',
  },
  {
    page: 'split',
    title: 'Is my test data fair?',
    text: 'Can text alone tell your members from your non-members? Then your attack score means little.',
    action: 'Check a published split',
  },
  {
    page: 'label',
    title: 'Is this label right?',
    text: 'What a GPT-2 feature is said to fire on, and the text it really fired on.',
    action: 'See a wrong label',
  },
]

export function HomePage({ go }: Pick<PageProps, 'go'>) {
  const [idea, setIdea] = useState('')
  return (
    <>
      <h1 className="mb-8 font-heading text-4xl leading-[1.05] text-balance sm:text-6xl">
        {app.headline}
      </h1>
      <IdeaForm
        label="What do you want to find out?"
        button="Plan my experiment"
        value={idea}
        onChange={setIdea}
        onSend={() => go('plan', { idea })}
      />
      <h2 className="mt-14 mb-4 font-semibold">Or try an example</h2>
      <ul className="m-0 grid list-none gap-4 p-0 sm:grid-cols-3">
        {EXAMPLES.map(({ page, title, text, action }) => (
          <li key={page}>
            <button
              type="button"
              onClick={() => go(page, { example: true })}
              className="flex h-full w-full cursor-pointer flex-col rounded-lg border p-5 text-left outline-none hover:border-primary focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="font-heading text-xl leading-tight">{title}</span>
              <span className="mt-2 mb-4 text-sm text-muted-foreground">{text}</span>
              <span className="mt-auto flex items-center gap-1.5 text-sm font-semibold text-primary">
                {action} <ArrowRight className="size-4" aria-hidden />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}
