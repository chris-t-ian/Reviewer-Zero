import { useEffect, useEffectEvent, useId, useState } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { IdeaForm } from '@/components/IdeaForm'
import { PageHeader } from '@/components/PageHeader'
import { ResultCard } from '@/components/ResultCard'
import { RunProgress } from '@/components/RunProgress'
import { Button } from '@/components/ui/button'
import { planCheck, recordedPlan, type Plan, type ResultCardData } from '@/lib/api'
import { app } from '@/lib/app'
import type { PageProps } from '@/lib/pages'
import { useRun } from '@/lib/useRun'

function ChangePlan({ onChange }: { onChange: (change: string) => void }) {
  const id = useId()
  const [change, setChange] = useState('')
  return (
    <form
      className="border-t p-5 sm:p-7"
      onSubmit={(event) => {
        event.preventDefault()
        if (change.trim()) onChange(change)
      }}
    >
      <label htmlFor={id} className="font-semibold">
        What should change?
      </label>
      <textarea
        id={id}
        rows={2}
        value={change}
        maxLength={app.plan.max_change_chars}
        placeholder="For example: I only have one GPU, use a smaller model."
        onChange={(event) => setChange(event.target.value)}
        className="mt-2 block w-full rounded-lg border border-input bg-background p-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      />
      <Button type="submit" variant="outline" disabled={!change.trim()} className="mt-3 h-11 px-4">
        Change the plan
      </Button>
    </form>
  )
}

export function PlanPage({ task, go }: PageProps) {
  const { run, start, stop } = useRun()
  const [idea, setIdea] = useState('')
  const [sent, setSent] = useState('') // the idea behind the plan on screen

  function send(text: string) {
    setIdea(text)
    setSent(text)
    void start(planCheck({ idea: text }))
  }
  const example = () => start(recordedPlan, true)
  function change(card: ResultCardData, text: string) {
    const previous = card.evidence.find((e) => e.kind === 'plan')?.plan as Plan
    void start(planCheck({ idea: sent || previous.question, change: text, previous }))
  }

  const begin = useEffectEvent(() => {
    if (task?.idea) send(task.idea)
    if (task?.example) {
      setSent('')
      void example()
    }
  })
  useEffect(() => begin(), [task])

  return (
    <>
      <PageHeader title="How would I test this?">
        Describe your idea. You get an experiment plan with baselines, a sample size and the result
        that would prove you wrong.
      </PageHeader>
      <div className="space-y-8">
        <IdeaForm
          label="Your idea"
          button="Plan my experiment"
          value={idea}
          busy={run.state === 'running'}
          onChange={setIdea}
          onSend={() => send(idea)}
        >
          <Button
            type="button"
            variant="outline"
            disabled={run.state === 'running'}
            className="h-11 px-5 text-base"
            onClick={() => {
              setSent('')
              void example()
            }}
          >
            Show an example plan
          </Button>
        </IdeaForm>
        {run.state === 'running' && (
          <RunProgress event={run.event} begin="Sending your idea" onStop={stop} />
        )}
        {run.state === 'failed' && <ErrorNote>{run.message}</ErrorNote>}
        {run.state === 'done' && (
          <section aria-label="Result" className="space-y-3">
            {run.example && (
              <p className="text-sm text-muted-foreground">
                Example: a plan this app made earlier, saved so that you can see it at once.
              </p>
            )}
            <ResultCard
              card={run.card}
              takeFocus
              nextButton={
                <Button className="mt-4 h-11 px-4" onClick={() => go('split')}>
                  Check my split now
                </Button>
              }
            >
              <ChangePlan onChange={(text) => change(run.card, text)} />
            </ResultCard>
          </section>
        )}
      </div>
    </>
  )
}
