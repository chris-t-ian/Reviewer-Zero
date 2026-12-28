import type { Snippet } from '@/lib/api'

/** The text a feature fired on, strongest first. The peak token is marked. */
export function Snippets({ word, snippets }: { word: string; snippets: Snippet[] }) {
  return (
    <div>
      <h3 className="font-semibold">The text this feature fired on</h3>
      <p className="mt-1 max-w-prose text-sm text-muted-foreground">
        Strongest first, in percent of the maximum activation. The token at the peak is marked: gray
        if the letters “{word}” appear within three tokens of it, also inside a longer word, and orange
        if not.
      </p>
      <ol className="mt-3 list-none p-0">
        {snippets.map((s, i) => (
          <li key={i} className="grid grid-cols-[4.5rem_1fr] items-center gap-4 border-t py-2.5">
            <span>
              <span className="text-sm tabular-nums">{s.strength}%</span>
              <span className="mt-0.5 block h-1.5 rounded-sm bg-muted" aria-hidden>
                <span
                  className="block h-full rounded-sm bg-muted-foreground"
                  style={{ width: `${s.strength}%` }}
                />
              </span>
            </span>
            <span className="break-words whitespace-pre-wrap">
              {s.before.trimStart()}
              <mark
                className={`rounded-sm px-0.5 font-semibold ${
                  s.hit ? 'bg-foreground/10 text-foreground' : 'bg-brand-soft text-brand-text'
                }`}
              >
                {s.token}
              </mark>
              {s.after}
              <span className="sr-only">{s.hit ? ' (letters present)' : ' (letters missing)'}</span>
            </span>
          </li>
        ))}
      </ol>
    </div>
  )
}
