import { useRef, useState } from 'react'
import { ResultCard } from '@/components/ResultCard'
import { RunProgress } from '@/components/RunProgress'
import { UploadForm } from '@/components/UploadForm'
import { CheckError, runSplitCheck, type CheckEvent, type ResultCardData } from '@/lib/api'
import { app } from '@/lib/app'

type Run =
  | { state: 'idle' }
  | { state: 'running'; event: CheckEvent | null }
  | { state: 'failed'; message: string }
  | { state: 'done'; card: ResultCardData; example: boolean }

const NO_COLUMNS = { text: '', member: '' }

export default function App() {
  const [run, setRun] = useState<Run>({ state: 'idle' })
  const abort = useRef<AbortController | null>(null)

  async function start(getFile: () => Promise<Blob>, columns: typeof NO_COLUMNS, example: boolean) {
    const controller = new AbortController()
    abort.current = controller
    setRun({ state: 'running', event: null })
    const show = (event: CheckEvent) => {
      if (event.type !== 'alive' && !controller.signal.aborted) setRun({ state: 'running', event })
    }
    try {
      const card = await runSplitCheck(await getFile(), columns, show, controller.signal)
      if (!controller.signal.aborted) setRun({ state: 'done', card, example })
    } catch (error) {
      if (controller.signal.aborted) return
      const message =
        error instanceof CheckError ? error.message : 'Something went wrong. Please try again.'
      setRun({ state: 'failed', message })
    }
  }

  async function example(): Promise<Blob> {
    const response = await fetch('/examples/gutenberg.csv')
    if (!response.ok) throw new CheckError('The example could not be loaded. Please try again.')
    return response.blob()
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-12">
      <header className="mb-10">
        <p className="text-sm font-semibold">
          {app.name}: <span className="font-normal text-muted-foreground">{app.subtitle}</span>
        </p>
        <h1 className="mt-6 font-heading text-4xl leading-[1.05] text-balance sm:text-5xl">
          Is my test data fair?
        </h1>
        <p className="mt-4 max-w-prose text-lg text-muted-foreground">
          If text alone can tell your members from your non-members, a membership inference attack
          can score well without detecting membership. Upload your split to find out.
        </p>
      </header>

      <main className="space-y-8">
        <UploadForm
          busy={run.state === 'running'}
          onCheck={(file, columns) => start(async () => file, columns, false)}
          onExample={() => start(example, NO_COLUMNS, true)}
        />
        {run.state === 'running' && (
          <RunProgress
            event={run.event}
            onStop={() => {
              abort.current?.abort()
              setRun({ state: 'idle' })
            }}
          />
        )}
        {run.state === 'failed' && (
          <p role="alert" className="rounded-lg bg-fail-soft p-4 font-medium text-fail">
            {run.message}
          </p>
        )}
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
            <ResultCard card={run.card} />
          </section>
        )}
      </main>
    </div>
  )
}
