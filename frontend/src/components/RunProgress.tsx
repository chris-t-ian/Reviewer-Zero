import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import type { CheckEvent } from '@/lib/api'

/** What the check is doing right now, from the latest event. */
export function RunProgress({ event, onStop }: { event: CheckEvent | null; onStop: () => void }) {
  let text = 'Uploading and reading your file'
  let percent: number | null = null
  if (event?.type === 'queued') {
    text =
      event.ahead === 1
        ? 'One other check is ahead of yours'
        : `${event.ahead} other checks are ahead of yours`
  } else if (event?.type === 'progress') {
    text = `Repeating the check with shuffled labels: ${event.done} of ${event.total}`
    percent = (event.done / event.total) * 100
  } else if (event?.type === 'step') {
    text = event.id === 'shuffles' ? 'Repeating the check with shuffled labels' : 'Training a text classifier on your split'
    percent = event.id === 'shuffles' && event.state === 'running' ? 0 : null
  }
  return (
    <div className="space-y-3 rounded-lg border p-5">
      <p role="status" className="font-medium tabular-nums">
        {text}
      </p>
      <Progress value={percent} aria-label="Progress of the check" />
      <Button type="button" variant="outline" onClick={onStop} className="h-11 px-4">
        Stop
      </Button>
    </div>
  )
}
