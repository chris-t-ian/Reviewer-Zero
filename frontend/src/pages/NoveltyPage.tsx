import { useEffect, useEffectEvent, useId, useState } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { FieldError } from '@/components/FieldError'
import { IdeaForm } from '@/components/IdeaForm'
import { PageHeader } from '@/components/PageHeader'
import { ResultCard } from '@/components/ResultCard'
import { RunProgress } from '@/components/RunProgress'
import { TextArea } from '@/components/TextArea'
import { Button } from '@/components/ui/button'
import { noveltyCheck, recorded, type ComparedPaper, type ResultCardData } from '@/lib/api'
import { app } from '@/lib/app'
import type { PageProps } from '@/lib/pages'
import { useRun } from '@/lib/useRun'

const EXAMPLE_IDEA =
  'Does the number of poisoned documents an attacker needs to backdoor an LLM grow with the size of the clean training set?'
const MAX_QUERIES = 8

interface QueriesProps {
  queries: string[]
  draft: string | null // the visitor's edits, null before the first one
  onType: (draft: string) => void
  onSearch: (queries: string[]) => void
}

function Queries({ queries, draft, onType, onSearch }: QueriesProps) {
  const id = useId()
  const text = draft ?? queries.join('\n')
  const edited = text.split('\n').map((q) => q.trim()).filter(Boolean)
  const tooMany = edited.length > MAX_QUERIES
  return (
    <details open={draft !== null || undefined} className="border-t p-5 sm:p-7">
      <summary className="cursor-pointer font-semibold">Edit the {queries.length} search queries</summary>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (edited.length && !tooMany) onSearch(edited)
        }}
      >
        <label htmlFor={id} className="mt-3 block text-sm text-muted-foreground">
          One query per line, at most {MAX_QUERIES}. Short queries of 3 to 5 words find most.
        </label>
        <TextArea id={id} rows={8} value={text} onChange={(event) => onType(event.target.value)} />
        {tooMany && (
          <FieldError>
            Please delete {edited.length - MAX_QUERIES} of the {edited.length} queries.
          </FieldError>
        )}
        <Button
          type="submit"
          variant="outline"
          disabled={!edited.length || tooMany}
          className="mt-3 h-11 px-4"
        >
          Search again
        </Button>
      </form>
    </details>
  )
}

const papersOf = (card: ResultCardData): ComparedPaper[] =>
  card.evidence.find((e) => e.kind === 'papers')?.papers ?? []
const queriesOf = (card: ResultCardData): string[] =>
  card.evidence.find((e) => e.kind === 'queries')?.queries ?? []

export function NoveltyPage({ task, go }: PageProps) {
  const { run, start, stop } = useRun()
  const [idea, setIdea] = useState('')
  const [sent, setSent] = useState('') // the idea behind the result on screen

  const [draft, setDraft] = useState<string | null>(null)

  function search(text: string) {
    setIdea(text)
    setSent(text)
    setDraft(null)
    void start(noveltyCheck({ idea: text }))
  }
  async function searchAgain(queries: string[]) {
    if (await start(noveltyCheck({ idea: sent, queries }), { keep: true })) setDraft(null)
  }
  function example() {
    setIdea(EXAMPLE_IDEA)
    setSent(EXAMPLE_IDEA)
    setDraft(null)
    void start(recorded('novelty'), { example: true })
  }
  const begin = useEffectEvent(() => {
    if (task?.idea) search(task.idea)
    else if (task?.example) example()
  })
  useEffect(() => begin(), [task])

  function next(card: ResultCardData) {
    const paper = papersOf(card)[0]
    const replicate = card.status === 'fail' && paper
    return (
      <Button
        className="mt-4 h-11 px-4"
        onClick={() =>
          go('plan', {
            idea: (replicate
              ? `Replicate the main result of the ${paper.title_withheld ? 'closest paper' : `paper “${paper.title}”`}. ${sent}`
              : sent
            ).slice(0, app.plan.max_idea_chars),
          })
        }
      >
        {replicate ? 'Draft a replication' : 'Plan my experiment'}
      </Button>
    )
  }

  return (
    <>
      <PageHeader title="Has this been done?">
        Describe your idea. We search arXiv and OpenAlex, read the three closest papers and show you
        quotes from them. This takes about a minute.
      </PageHeader>
      <p className="-mt-2 mb-8 max-w-prose rounded-lg bg-muted p-4 text-sm">
        <strong>Preview.</strong> This check still makes mistakes. We tested it on 18 ideas, three times
        each, and improved it with the same ideas. For the 9 ideas that had been done, it said so in 19
        of 27 runs. For the other 9, its verdict was acceptable in 18 of 27 runs. Read the quotes, and
        search yourself before you rely on it.
      </p>
      <div className="space-y-8">
        <IdeaForm
          label="Your idea"
          button="Search for it"
          value={idea}
          busy={run.state === 'running'}
          searches
          onChange={setIdea}
          onSend={() => search(idea)}
        >
          <Button
            type="button"
            variant="outline"
            disabled={run.state === 'running'}
            className="h-11 px-5 text-base"
            onClick={example}
          >
            Show an example
          </Button>
        </IdeaForm>
        {run.state === 'running' && (
          <RunProgress
            event={run.event}
            begin="Sending your idea"
            queries={run.queries}
            onStop={stop}
          />
        )}
        {run.state === 'failed' && <ErrorNote takeFocus>{run.message}</ErrorNote>}
        {run.state === 'done' && (
          <section aria-label="Result" className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {run.example && 'Example: a search this app ran earlier, saved so that you can see it at once. '}
              Idea: {sent}
            </p>
            {run.error && (
              <ErrorNote takeFocus>{`${run.error} This is still the earlier result.`}</ErrorNote>
            )}
            <ResultCard
              card={run.card}
              takeFocus={!run.error}
              nextButton={next(run.card)}
              go={go}
              facts={{
                check: 'novelty',
                status: run.card.status,
                idea: sent,
                papers: papersOf(run.card),
              }}
            >
              <Queries
                queries={queriesOf(run.card)}
                draft={draft}
                onType={setDraft}
                onSearch={(queries) => void searchAgain(queries)}
              />
            </ResultCard>
          </section>
        )}
      </div>
    </>
  )
}
