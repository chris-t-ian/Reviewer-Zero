import { useEffect, useEffectEvent } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { PageHeader } from '@/components/PageHeader'
import { ResultCard } from '@/components/ResultCard'
import { RunProgress } from '@/components/RunProgress'
import { SplitMethod } from '@/components/SplitMethod'
import { UploadForm } from '@/components/UploadForm'
import {
  CheckError,
  splitCheck,
  type Facts,
  type ResultCardData,
  type RunCheck,
} from '@/lib/api'
import type { PageProps } from '@/lib/pages'
import { useRun } from '@/lib/useRun'

const example: RunCheck = async (onEvent, signal) => {
  const response = await fetch('/examples/gutenberg.csv', { signal }).catch(() => null)
  if (!response?.ok) throw new CheckError('The example could not be loaded. Please try again.')
  return splitCheck(await response.blob(), { text: '', member: '' })(onEvent, signal)
}

/** Only the numbers leave the page again. The words on the card do not. */
function facts(card: ResultCardData): Facts {
  const value = (label: string) => card.numbers.find((n) => n.label === label)?.value ?? ''
  const [members, nonmembers] = value('Texts checked').split(' + ').map(Number)
  return {
    check: 'split',
    status: card.status,
    auc: value('AUC'),
    p: value('p-value'),
    members,
    nonmembers,
  }
}

export function SplitPage({ task, go }: PageProps) {
  const { run, start, stop } = useRun()
  const begin = useEffectEvent(() => start(example, { example: true }))
  useEffect(() => {
    if (task?.example) begin()
  }, [task])

  return (
    <>
      <PageHeader title="Is my test data fair?">
        If text alone can tell your members from your non-members, a membership inference attack can
        score well without detecting membership. We test this by training a simple text classifier on
        your split.
      </PageHeader>
      <div className="space-y-8">
        <UploadForm
          busy={run.state === 'running'}
          onCheck={(file, columns) => start(splitCheck(file, columns))}
          onExample={() => start(example, { example: true })}
        />
        {run.state === 'running' && (
          <RunProgress event={run.event} begin="Uploading and reading your file" onStop={stop} />
        )}
        {run.state === 'failed' && <ErrorNote takeFocus>{run.message}</ErrorNote>}
        {run.state === 'done' && (
          <section aria-label="Result" className="space-y-3">
            {run.example && (
              <p className="text-sm text-muted-foreground">
                Example: 2,000 excerpts from Project Gutenberg books, split as in a{' '}
                <a
                  className="text-primary underline underline-offset-4"
                  href="https://arxiv.org/abs/2406.16201"
                  target="_blank"
                  rel="noreferrer"
                >
                  published membership inference benchmark
                </a>
                .
              </p>
            )}
            <ResultCard card={run.card} takeFocus go={go} facts={facts(run.card)} />
          </section>
        )}
        <SplitMethod />
      </div>
    </>
  )
}
