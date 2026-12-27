export function ErrorNote({ children }: { children: string }) {
  return (
    <p role="alert" className="rounded-lg bg-fail-soft p-4 font-medium text-fail">
      {children}
    </p>
  )
}
