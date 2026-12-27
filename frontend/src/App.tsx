import { useEffect, useState, useSyncExternalStore } from 'react'
import { app } from '@/lib/app'
import type { PageName, Task } from '@/lib/pages'
import { HomePage } from '@/pages/HomePage'
import { LabelPage } from '@/pages/LabelPage'
import { NoveltyPage } from '@/pages/NoveltyPage'
import { PlanPage } from '@/pages/PlanPage'
import { SplitPage } from '@/pages/SplitPage'

const PAGES = [
  { key: 'novelty', name: 'Prior work', page: NoveltyPage },
  { key: 'plan', name: 'Plan', page: PlanPage },
  { key: 'split', name: 'Test data', page: SplitPage },
  { key: 'label', name: 'Feature labels', page: LabelPage },
] as const

const useHash = () =>
  useSyncExternalStore(
    (notify) => {
      window.addEventListener('hashchange', notify)
      return () => window.removeEventListener('hashchange', notify)
    },
    () => window.location.hash,
  )

export default function App() {
  const hash = useHash()
  const current = PAGES.find((p) => hash === `#/${p.key}`)?.key ?? 'home'
  // A page stays mounted once opened, so a running check or its result survives a look elsewhere.
  const [opened, setOpened] = useState<string[]>([current])
  if (!opened.includes(current)) setOpened([...opened, current])
  const [tasks, setTasks] = useState<Partial<Record<PageName, Task>>>({})
  useEffect(() => window.scrollTo(0, 0), [current])

  function go(page: PageName, task?: Task) {
    if (task) setTasks((old) => ({ ...old, [page]: { ...task } }))
    window.location.hash = `#/${page}`
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <header className="mb-10 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <a href="#/" className="py-1 font-semibold underline-offset-8 hover:underline">
          {app.name} <span className="font-normal text-muted-foreground">{app.subtitle}</span>
        </a>
        <nav aria-label="Checks" className="flex flex-wrap gap-x-5">
          {PAGES.map((p) => (
            <a
              key={p.key}
              href={`#/${p.key}`}
              aria-current={p.key === current ? 'page' : undefined}
              className="py-1 underline-offset-8 hover:underline aria-[current=page]:font-semibold aria-[current=page]:underline"
            >
              {p.name}
            </a>
          ))}
        </nav>
      </header>
      <main>
        <div hidden={current !== 'home'}>{opened.includes('home') && <HomePage go={go} />}</div>
        {PAGES.filter((p) => opened.includes(p.key)).map(({ key, page: Page }) => (
          <div key={key} hidden={key !== current}>
            <Page task={tasks[key] ?? null} go={go} />
          </div>
        ))}
      </main>
    </div>
  )
}
