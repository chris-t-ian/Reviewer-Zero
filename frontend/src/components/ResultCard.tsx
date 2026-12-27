import { CircleCheck, CircleHelp, CircleX, TriangleAlert } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { ShufflePlot } from '@/components/ShufflePlot'
import { Card } from '@/components/ui/card'
import type { ResultCardData, Status } from '@/lib/api'

const LOOK: Record<Status, { icon: typeof CircleX; label: string; tone: string }> = {
  ok: { icon: CircleCheck, label: 'Passed', tone: 'bg-ok-soft text-ok' },
  warning: { icon: TriangleAlert, label: 'Take care', tone: 'bg-warn-soft text-warn' },
  fail: { icon: CircleX, label: 'Failed', tone: 'bg-fail-soft text-fail' },
  unsure: { icon: CircleHelp, label: 'Not sure', tone: 'bg-muted text-muted-foreground' },
}

/** One layout for every check: verdict, numbers, evidence, next step. */
export function ResultCard({ card }: { card: ResultCardData }) {
  const { icon: Icon, label, tone } = LOOK[card.status]
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus(), [card])

  return (
    <Card className="gap-0 overflow-hidden rounded-lg py-0">
      <div className="p-5 sm:p-7">
        <p className={`mb-3 inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm font-semibold ${tone}`}>
          <Icon className="size-4" aria-hidden />
          {label}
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

      <dl className="grid grid-cols-1 gap-px border-y bg-border sm:grid-cols-3">
        {card.numbers.map((number) => (
          <div key={number.label} className="bg-card px-5 py-4 sm:px-7">
            <dt className="text-sm text-muted-foreground">{number.label}</dt>
            <dd className="m-0 text-2xl font-semibold tabular-nums">{number.value}</dd>
            {number.note && <dd className="m-0 text-sm text-muted-foreground">{number.note}</dd>}
          </div>
        ))}
      </dl>

      {card.evidence.map((item) => (
        <div key={item.kind} className="p-5 sm:p-7">
          <ShufflePlot real={item.real} asHigh={item.as_high} shuffled={item.shuffled} />
        </div>
      ))}

      {card.warnings.length > 0 && (
        <ul className="m-0 list-none space-y-2 px-5 pb-5 text-sm sm:px-7 sm:pb-7">
          {card.warnings.map((warning) => (
            <li key={warning} className="flex gap-2">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden />
              {warning}
            </li>
          ))}
        </ul>
      )}

      <div className="border-t bg-muted p-5 sm:p-7">
        <h3 className="font-semibold">Next step: {card.next_step.title}</h3>
        <p className="mt-1 max-w-prose">{card.next_step.text}</p>
      </div>
    </Card>
  )
}
