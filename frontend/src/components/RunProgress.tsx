import { useEffect, useRef } from 'react'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import type { CheckEvent } from '@/lib/api'

const STEPS: Record<string, string> = {
  classifier: 'Training a text classifier on your split',
  shuffles: 'Repeating the check with shuffled labels',
  design: 'Designing the experiment',
  checks: 'Checking the plan',
  repair: 'Repairing what the checks found',
  queries: 'Writing search queries',
  search: 'Searching arXiv and OpenAlex. arXiv allows one search every 3 seconds',
  pick: 'Picking the closest papers',
  read: 'Reading the closest papers',
  judge: 'Comparing them with your idea',
}

interface Props {
  event: CheckEvent | null
  begin: string // shown until the first event arrives
  onStop: () => void
  queries?: string[]
}

/** What the check is doing right now, from the latest event. */
export function RunProgress({ event, begin, onStop, queries = [] }: Props) {
  const box = useRef<HTMLDivElement>(null)
  // The button that started the check is disabled now, so take over its keyboard focus.
  useEffect(() => box.current?.focus(), [])

  let step = begin
  let count = ''
  let percent: number | null = null
  if (event?.type === 'queued') {
    step =
      event.ahead === 1
        ? 'One other check has to end first'
        : `${event.ahead} other checks have to end first`
  } else if (event?.type === 'progress') {
    step = STEPS[event.id] ?? begin
    count = `${event.done} of ${event.total}`
    percent = (event.done / event.total) * 100
  } else if (event?.type === 'step') {
    step = STEPS[event.id] ?? begin
    if (event.id === 'shuffles') percent = event.state === 'running' ? 0 : 100
  }
  return (
    <div
      ref={box}
      tabIndex={-1}
      role="group"
      aria-label="Check in progress"
      className="space-y-3 rounded-lg border p-5 outline-none"
    >
      <p className="flex flex-wrap justify-between gap-x-4 font-medium">
        <span role="status">{step}</span>
        <span className="text-muted-foreground tabular-nums">{count}</span>
      </p>
      <Progress value={percent} aria-label="Progress of the check" />
      {queries.length > 0 && (
        <div className="text-sm">
          <p className="font-medium">Search queries</p>
          <ul className="m-0 mt-1 list-none p-0 text-muted-foreground sm:columns-2">
            {queries.map((query) => (
              <li key={query}>{query}</li>
            ))}
          </ul>
        </div>
      )}
      <Button type="button" variant="outline" onClick={onStop} className="h-11 px-4">
        Stop
      </Button>
    </div>
  )
}
