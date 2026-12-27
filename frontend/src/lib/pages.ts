import type { CheckName } from '@/lib/api'

export type PageName = CheckName

/** What the start page asks a page to do. A new object each time, so the same task can run again. */
export interface Task {
  example?: boolean
  idea?: string
  word?: string // for the label page
}

export interface PageProps {
  task: Task | null
  go: (page: PageName, task?: Task) => void
}
