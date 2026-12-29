import { CircleCheck, CircleHelp, CircleX, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import { ChatPanel } from '@/components/ChatPanel'
import { CopyButton } from '@/components/CopyButton'
import { Feedback } from '@/components/Feedback'
import { PapersView } from '@/components/PapersView'
import { PlanView } from '@/components/PlanView'
import { ShufflePlot } from '@/components/ShufflePlot'
import { Snippets } from '@/components/Snippets'
import { TellingWords } from '@/components/TellingWords'
import { Card } from '@/components/ui/card'
import type { Evidence, Facts, ResultCardData, Status } from '@/lib/api'
import type { PageProps } from '@/lib/pages'

const LOOK: Record<Status, { icon: typeof CircleX; tone: string }> = {
  ok: { icon: CircleCheck, tone: 'bg-ok-soft text-ok' },
  warning: { icon: TriangleAlert, tone: 'border border-brand text-brand-text' },
  fail: { icon: CircleX, tone: 'bg-brand-soft text-brand-text' },
  unsure: { icon: CircleHelp, tone: 'bg-muted text-muted-foreground' },
}
const BADGE: Record<Exclude<ResultCardData['check'], 'plan'>, Record<Status, string>> = {
  split: { ok: 'Passed', warning: 'Small shift', fail: 'Clear shift', unsure: 'Not sure' },
  novelty: { ok: 'Nothing found', warning: 'Partly done', fail: 'Already done', unsure: 'Not sure' },
  label: { ok: 'Holds', warning: 'Only when strong', fail: 'Wrong', unsure: 'Unclear' },
}

function badge(card: ResultCardData): string {
  if (card.check !== 'plan') return BADGE[card.check][card.status]
  const checks = card.evidence.flatMap((item) => (item.kind === 'plan' ? item.checks : []))
  return `${checks.filter((check) => check.status === 'ok').length} of ${checks.length} checks passed`
}

function EvidenceBlock({ item, weak }: { item: Evidence; weak: boolean }) {
  switch (item.kind) {
    case 'shuffles':
      return <ShufflePlot real={item.real} asHigh={item.as_high} shuffled={item.shuffled} weak={weak} />
    case 'words':
      return <TellingWords words={item.words} />
    case 'snippets':
      return <Snippets word={item.word} snippets={item.snippets} />
    case 'plan':
      return <PlanView plan={item.plan} checks={item.checks} />
    case 'papers':
      return <PapersView papers={item.papers} />
    case 'queries':
      return null // shown by the page, which lets the visitor edit them
  }
}

interface Props {
  card: ResultCardData
  takeFocus?: boolean
  nextButton?: ReactNode
  children?: ReactNode // what else the visitor can do with this result
  facts: Facts
  go: PageProps['go']
}

/** One layout for every check: verdict, numbers, evidence, next step. */
export function ResultCard({ card, takeFocus, nextButton, children, facts, go }: Props) {
  const { icon: Icon, tone } = LOOK[card.status]
  const heading = useRef<HTMLHeadingElement>(null)
  // After a long check, bring the visitor to the result.
  useEffect(() => {
    if (takeFocus) heading.current?.focus()
  }, [card, takeFocus])

  return (
    <Card className="gap-0 overflow-hidden rounded-lg py-0">
      <div className="p-5 sm:p-7">
        <p className={`mb-3 inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm font-semibold ${tone}`}>
          <Icon className="size-4" aria-hidden />
          {badge(card)}
        </p>
        <h2
          ref={heading}
          tabIndex={-1}
          className="font-heading text-2xl leading-tight text-balance outline-none sm:text-3xl"
        >
          {card.verdict}
        </h2>
        <p className="mt-3 max-w-prose text-muted-foreground">{card.detail}</p>
      </div>

      {card.numbers.length > 0 && (
        <dl className="grid grid-cols-1 gap-px border-y bg-border sm:grid-cols-3">
          {card.numbers.map((number) => (
            <div key={number.label} className="bg-card px-5 py-4 sm:px-7">
              <dt className="text-sm text-muted-foreground">{number.label}</dt>
              <dd className="m-0 text-2xl font-semibold tabular-nums">{number.value}</dd>
              {number.note && <dd className="m-0 text-sm text-muted-foreground">{number.note}</dd>}
            </div>
          ))}
        </dl>
      )}

      {card.evidence.filter((item) => item.kind !== 'queries').map((item) => (
        <div key={item.kind} className="border-b p-5 last:border-b-0 sm:p-7">
          <EvidenceBlock item={item} weak={card.status === 'fail' || card.status === 'warning'} />
        </div>
      ))}

      {card.warnings.length > 0 && (
        <ul className="m-0 list-none space-y-2 p-5 text-sm sm:p-7">
          {card.warnings.map((warning) => (
            <li key={warning} className="flex gap-2">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
              {warning}
            </li>
          ))}
        </ul>
      )}

      <div className="border-t bg-muted p-5 sm:p-7">
        <h3 className="font-semibold">Next step: {card.next_step.title}</h3>
        <p className="mt-1 max-w-prose">{card.next_step.text}</p>
        {nextButton}
      </div>

      {children}
      {card.copy_text && card.check === 'plan' && (
        <div className="border-t px-5 pt-2 pb-5 sm:px-7">
          <CopyButton text={card.copy_text} label="Copy as Markdown" />
        </div>
      )}
      {card.copy_text && card.check === 'split' && (
        <div className="border-t p-5 sm:p-7">
          <h3 className="font-semibold">Methods paragraph for your paper</h3>
          <p className="mt-2 max-w-prose">{card.copy_text}</p>
          <CopyButton text={card.copy_text} label="Copy paragraph" />
        </div>
      )}
      <ChatPanel facts={facts} go={go} />
      <Feedback check={card.check} />
    </Card>
  )
}
