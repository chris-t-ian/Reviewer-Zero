import { Popover } from '@base-ui/react/popover'
import { Menu, X } from 'lucide-react'
import { useRef, useState, type RefObject } from 'react'
import { PreviewTag } from '@/components/PreviewTag'
import { Button } from '@/components/ui/button'
import { CHECKS, INFO } from '@/lib/pages'

const LINK =
  'flex min-h-11 items-center rounded-md px-3 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:font-semibold aria-[current=page]:text-primary'

interface Props {
  current: string
  main: RefObject<HTMLElement | null> // gets the focus after a link was chosen
}

export function SiteMenu({ current, main }: Props) {
  const [open, setOpen] = useState(false)
  const chosen = useRef(false)
  function change(next: boolean) {
    if (next) chosen.current = false
    setOpen(next)
  }
  /** Returning `main` would focus its first field instead, which opens the keyboard on a phone. */
  function afterClose() {
    if (!chosen.current) return true
    main.current?.focus({ preventScroll: true })
    return false
  }
  const link = (page: string, title: string, preview?: boolean) => (
    <li key={page}>
      <a
        href={`#/${page}`}
        aria-current={page === current ? 'page' : undefined}
        className={LINK}
        onClick={() => {
          chosen.current = true
          setOpen(false)
        }}
      >
        {title}
        {preview && <PreviewTag />}
      </a>
    </li>
  )
  return (
    <Popover.Root open={open} onOpenChange={change}>
      <Popover.Trigger
        render={<Button variant="outline" className="size-11" aria-label="Menu" />}
      >
        {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner side="bottom" align="end" sideOffset={8} collisionPadding={16} className="z-50">
          <Popover.Popup
            aria-label="Menu"
            finalFocus={afterClose}
            className="max-h-(--available-height) w-72 max-w-(--available-width) overflow-y-auto rounded-lg border bg-card p-2 shadow-lg outline-none"
          >
            <nav aria-label="Menu">
              <p id="menu-checks" className="px-3 pt-2 pb-1 text-sm text-muted-foreground">
                Checks
              </p>
              <ul aria-labelledby="menu-checks" className="m-0 list-none p-0">
                {CHECKS.map((c) => link(c.page, c.title, c.preview))}
              </ul>
              <p id="menu-info" className="mt-2 border-t px-3 pt-4 pb-1 text-sm text-muted-foreground">
                This app
              </p>
              <ul aria-labelledby="menu-info" className="m-0 list-none p-0">
                {INFO.map((i) => link(i.page, i.title))}
              </ul>
            </nav>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
