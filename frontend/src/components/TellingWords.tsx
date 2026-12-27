import type { TellingWord } from '@/lib/api'

function Share({ percent, strong }: { percent: number; strong: boolean }) {
  return (
    <td className="py-1.5 pr-4">
      <span className="flex items-center gap-2">
        <span className="w-10 text-right tabular-nums">{percent}%</span>
        <span className="h-2.5 w-full max-w-40 rounded-sm bg-muted" aria-hidden>
          <span
            className={`block h-full rounded-sm ${strong ? 'bg-primary' : 'bg-muted-foreground/60'}`}
            style={{ width: `${percent}%` }}
          />
        </span>
      </span>
    </td>
  )
}

/** Shown in the visitor's browser only. */
export function TellingWords({ words }: { words: TellingWord[] }) {
  return (
    <div>
      <h3 className="font-semibold">Words that give the groups away</h3>
      <p className="mt-1 max-w-prose text-sm text-muted-foreground">
        How many texts of each group contain them. Very common words here often mean that one group has longer texts. We do not keep these words.
      </p>
      <table className="mt-3 w-full text-left">
        <thead className="text-sm text-muted-foreground">
          <tr>
            <th className="w-1/4 pr-4 font-normal">Word</th>
            <th className="w-3/8 font-normal">Members</th>
            <th className="w-3/8 font-normal">Non-members</th>
          </tr>
        </thead>
        <tbody>
          {words.map((w) => (
            <tr key={w.word} className="border-t">
              <th scope="row" className="py-1.5 pr-4 font-semibold break-all">
                {w.word}
              </th>
              <Share percent={w.members} strong={w.members > w.nonmembers} />
              <Share percent={w.nonmembers} strong={w.nonmembers > w.members} />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
