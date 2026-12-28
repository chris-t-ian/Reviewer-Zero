import type { CheckName } from '@/lib/api'

export type PageName = CheckName

/** The checks in the order of the start page and the menu. */
export const CHECKS: { page: PageName; title: string; preview?: true }[] = [
  { page: 'novelty', title: 'Has this been done?', preview: true },
  { page: 'plan', title: 'How would I test this?' },
  { page: 'split', title: 'Is my test data fair?' },
  { page: 'label', title: 'Is this label right?' },
]

/** Pages about the app itself, in the menu and at the bottom of every page. */
export const INFO = [
  { page: 'about', title: 'About' },
  { page: 'privacy', title: 'Privacy notice' },
  { page: 'terms', title: 'Terms of use' },
  { page: 'legal', title: 'Legal notice' },
] as const

export type InfoName = (typeof INFO)[number]['page']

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
