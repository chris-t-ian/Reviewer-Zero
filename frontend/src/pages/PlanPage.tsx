import { useEffect, useEffectEvent, useId, useState } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { IdeaForm } from '@/components/IdeaForm'
import { PageHeader } from '@/components/PageHeader'
import { ResultCard } from '@/components/ResultCard'
import { RunProgress } from '@/components/RunProgress'
import { TextArea } from '@/components/TextArea'
import { Button } from '@/components/ui/button'
import { planCheck, recorded, type Plan, type ResultCardData } from '@/lib/api'
import { app } from '@/lib/app'
import type { PageProps } from '@/lib/pages'
import { useRun } from '@/lib/useRun'

const planOf = (card: ResultCardData) =>
  card.evidence.find((e) => e.kind === 'plan')?.plan as Plan

interface ChangeProps {
  change: string
  onType: (change: string) => void
  onSend: () => void
}

function ChangePlan({ change, onType, onSend }: ChangeProps) {
  const id = useId()
  return (
    <form
      className="border-t p-5 sm:p-7"
      onSubmit={(event) => {
        event.preventDefault()
        if (change.trim()) onSend()
      }}
    >
      <label htmlFor={id} className="font-semibold">
        What should change?
      </label>
      <TextArea
        id={id}
        rows={2}
        value={change}
        maxLength={app.plan.max_change_chars}
        placeholder="For example: I only have one GPU, use a smaller model."
        onChange={(event) => onType(event.target.value)}
        aria-describedby={`${id}-note`}
      />
      <p id={`${id}-note`} className="mt-2 text-sm text-muted-foreground">
        This text and the plan go to the same language model as your idea. We do not store them.
        Don't enter personal or confidential data.
      </p>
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

  const [change, setChange] = useState('')

  function send(text: string) {
    setIdea(text)
    setSent(text)
    void start(planCheck({ idea: text }))
  }
  const example = () => start(recorded('plan'), { example: true })
  async function sendChange(card: ResultCardData) {
    const previous = planOf(card)
    const check = planCheck({ idea: sent || previous.question, change, previous })
    if (await start(check, { keep: true })) setChange('')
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
        {run.state === 'failed' && <ErrorNote takeFocus>{run.message}</ErrorNote>}
        {run.state === 'done' && (
          <section aria-label="Result" className="space-y-3">
            {run.example && (
              <p className="text-sm text-muted-foreground">
                Example: a plan this app made earlier, saved so that you can see it at once.
              </p>
            )}
            {run.error && (
              <ErrorNote takeFocus>{`${run.error} Your plan has not changed.`}</ErrorNote>
            )}
            <ResultCard
              card={run.card}
              takeFocus={!run.error}
              go={go}
              facts={{ check: 'plan', plan: planOf(run.card) }}
              nextButton={
                <Button className="mt-4 h-11 px-4" onClick={() => go('split')}>
                  Check my split now
                </Button>
              }
            >
              <ChangePlan
                change={change}
                onType={setChange}
                onSend={() => void sendChange(run.card)}
              />
            </ResultCard>
          </section>
        )}
      </div>
    </>
  )
}
