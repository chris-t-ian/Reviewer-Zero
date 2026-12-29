import type { ReactNode } from 'react'

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-10">
      <h1 className="font-heading text-4xl leading-[1.05] text-balance sm:text-5xl">{title}</h1>
      {children && <p className="mt-4 max-w-prose text-lg text-muted-foreground">{children}</p>}
    </div>
  )
}
