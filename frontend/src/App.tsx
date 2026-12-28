import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { SiteMenu } from '@/components/SiteMenu'
import { app } from '@/lib/app'
import { CHECKS, INFO, type PageName, type Task } from '@/lib/pages'
import { HomePage } from '@/pages/HomePage'
import { InfoPage } from '@/pages/InfoPages'
import { LabelPage } from '@/pages/LabelPage'
import { NoveltyPage } from '@/pages/NoveltyPage'
import { PlanPage } from '@/pages/PlanPage'
import { SplitPage } from '@/pages/SplitPage'

const PAGES = { novelty: NoveltyPage, plan: PlanPage, split: SplitPage, label: LabelPage }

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
  const check = CHECKS.find((c) => hash === `#/${c.page}`)
  const info = INFO.find((i) => hash === `#/${i.page}`)
  const current = check?.page ?? info?.page ?? 'home'
  const title = check?.title ?? info?.title
  // The page of a check stays mounted once opened, so a running check or its result survives a look elsewhere.
  const [opened, setOpened] = useState<string[]>([current])
  if (!opened.includes(current)) setOpened([...opened, current])
  const [tasks, setTasks] = useState<Partial<Record<PageName, Task>>>({})
  const main = useRef<HTMLElement>(null)
  const shown = useRef(current)
  useEffect(() => {
    window.scrollTo(0, 0)
    // Keyboard and screen reader users go on from the new page, not from the link they left.
    if (shown.current !== current) main.current?.focus({ preventScroll: true })
    shown.current = current
  }, [current])
  useEffect(() => {
    document.title = title ? `${title} · ${app.name}` : app.name
  }, [title])

  function go(page: PageName, task?: Task) {
    if (task) setTasks((old) => ({ ...old, [page]: { ...task } }))
    window.location.hash = `#/${page}`
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <header className="mb-10 flex items-center justify-between gap-4">
        <a href="#/" className="py-1 font-semibold underline-offset-8 hover:underline">
          {app.name} <span className="font-normal text-muted-foreground">{app.subtitle}</span>
        </a>
        <SiteMenu current={current} main={main} />
      </header>
      <main ref={main} tabIndex={-1} className="outline-none">
        <div hidden={current !== 'home'}>{opened.includes('home') && <HomePage go={go} />}</div>
        {CHECKS.filter((c) => opened.includes(c.page)).map(({ page }) => {
          const Page = PAGES[page]
          return (
            <div key={page} hidden={page !== current}>
              <Page task={tasks[page] ?? null} go={go} />
            </div>
          )
        })}
        {info && <InfoPage name={info.page} />}
      </main>
      <footer className="mt-16 border-t pt-4 text-sm text-muted-foreground">
        <nav aria-label="About this app" className="flex flex-wrap gap-x-6">
          {INFO.map((i) => (
            <a
              key={i.page}
              href={`#/${i.page}`}
              aria-current={i.page === current ? 'page' : undefined}
              onClick={() => i.page === current && window.scrollTo(0, 0)}
              className="py-2 underline-offset-4 hover:underline aria-[current=page]:font-semibold"
            >
              {i.title}
            </a>
          ))}
        </nav>
      </footer>
    </div>
  )
}
