import { useState, useSyncExternalStore } from 'react'
import { app } from '@/lib/app'
import { LabelPage } from '@/pages/LabelPage'
import { SplitPage } from '@/pages/SplitPage'

const PAGES = [
  { hash: '#/split', name: 'Test data', page: SplitPage },
  { hash: '#/label', name: 'Feature labels', page: LabelPage },
]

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
  const current = PAGES.find((p) => p.hash === hash) ?? PAGES[0]
  // A page stays mounted once opened, so a running check or its result survives a look elsewhere.
  const [opened, setOpened] = useState([current.hash])
  if (!opened.includes(current.hash)) setOpened([...opened, current.hash])
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <header className="mb-10 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <p className="font-semibold">
          {app.name} <span className="font-normal text-muted-foreground">{app.subtitle}</span>
        </p>
        <nav aria-label="Checks" className="flex gap-5">
          {PAGES.map((p) => (
            <a
              key={p.hash}
              href={p.hash}
              aria-current={p === current ? 'page' : undefined}
              className="py-1 underline-offset-8 hover:underline aria-[current=page]:font-semibold aria-[current=page]:underline"
            >
              {p.name}
            </a>
          ))}
        </nav>
      </header>
      <main>
        {PAGES.filter((p) => opened.includes(p.hash)).map(({ hash: key, page: Page }) => (
          <div key={key} hidden={key !== current.hash}>
            <Page />
          </div>
        ))}
      </main>
    </div>
  )
}
