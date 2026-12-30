import { ArrowDown, CircleCheck, CircleHelp, CircleX, TriangleAlert } from 'lucide-react'
import type { Plan, PlanCheck } from '@/lib/api'

const MARK = {
  ok: { icon: CircleCheck, tone: 'text-ok', name: 'Passed' },
  warning: { icon: TriangleAlert, tone: 'text-brand-text', name: 'Worth a look' },
  fail: { icon: CircleX, tone: 'text-brand-text', name: 'Gap' },
  unsure: { icon: CircleHelp, tone: 'text-muted-foreground', name: 'Not checked' },
}

const Arrow = () => (
  <div className="flex justify-center py-1.5 text-muted-foreground" aria-hidden>
    <ArrowDown className="size-5" />
  </div>
)

function Box({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border p-4">
      <h4 className="text-sm text-muted-foreground">{title}</h4>
      {children}
    </div>
  )
}

/** Drawn by code from the structured plan: data, compared groups, measurement. */
function Setup({ plan }: { plan: Plan }) {
  const { n, unit } = plan.sample_size
  // The tested condition first, then what it is compared with.
  const groups = [...plan.groups].sort((a, b) => +(b.role === 'tested') - +(a.role === 'tested'))
  return (
    <div>
      <h3 className="mb-3 font-semibold">Setup</h3>
      <Box title="Data">
        <p className="font-semibold">{plan.data.name || 'Not given'}</p>
        <p className="mt-1 text-sm">{plan.data.what}</p>
      </Box>
      <Arrow />
      <ul className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2">
        {groups.map((group, i) => (
          <li
            key={i}
            className={`rounded-lg border-2 p-4 ${group.role === 'tested' ? 'border-primary' : 'border-dashed border-input'}`}
          >
            <p
              className={`text-sm font-medium ${group.role === 'tested' ? 'text-primary' : 'text-muted-foreground'}`}
            >
              {group.role === 'tested' ? 'Tested' : 'Baseline'}
            </p>
            <p className="font-semibold">{group.name}</p>
            <p className="mt-1 text-sm">{group.what}</p>
          </li>
        ))}
      </ul>
      <Arrow />
      <Box title="Measurement">
        <p className="font-semibold">
          {plan.metric.name || 'No metric given'}
          {plan.metric.name && (
            <span className="font-normal text-muted-foreground"> ({plan.metric.better} is better)</span>
          )}
        </p>
        <p className="mt-1 text-sm">
          {plan.seeds ? `${plan.seeds} random ${plan.seeds === 1 ? 'seed' : 'seeds'}` : 'Seeds not given'}
          {', '}
          {n ? `${n.toLocaleString('en-US')} ${unit}` : 'sample size not given'}
        </p>
      </Box>
    </div>
  )
}

export function PlanView({ plan, checks }: { plan: Plan; checks: PlanCheck[] }) {
  return (
    <div className="space-y-7">
      <Setup plan={plan} />
      <div className="border-l-4 border-primary bg-muted p-5">
        <h3 className="font-semibold">What would prove you wrong</h3>
        <p className="mt-1 max-w-prose text-lg">{plan.falsified_if || 'Not given.'}</p>
      </div>
      <div className="grid gap-7 sm:grid-cols-2">
        <div>
          <h3 className="font-semibold">Automatic checks</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            The checks look for gaps in the plan. They don't replace an expert's review.
          </p>
          <ul className="m-0 mt-2 list-none space-y-2.5 p-0 text-sm">
            {checks.map((check) => {
              const { icon: Icon, tone, name } = MARK[check.status]
              return (
                <li key={check.name} className="flex gap-2">
                  <Icon className={`mt-0.5 size-4 shrink-0 ${tone}`} aria-label={name} role="img" />
                  <span className="min-w-0 break-words">
                    <strong className="font-semibold">{check.name}.</strong> {check.message}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
        <div>
          <h3 className="font-semibold">What could mislead you</h3>
          <ul className="m-0 mt-2 list-disc space-y-2.5 pl-4 text-sm">
            {plan.threats_to_validity.map((threat, i) => (
              <li key={i}>{threat}</li>
            ))}
          </ul>
        </div>
      </div>
      <div className="space-y-4">
        <div>
          <h3 className="font-semibold">Why this setup</h3>
          <p className="mt-1 max-w-prose">{plan.rationale}</p>
        </div>
        <div>
          <h3 className="font-semibold">Expected outcome</h3>
          <p className="mt-1 max-w-prose">{plan.expected_outcome}</p>
        </div>
      </div>
    </div>
  )
}
