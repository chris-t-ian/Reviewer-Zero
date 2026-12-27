import { useEffect, useEffectEvent, useMemo, useState } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { PageHeader } from '@/components/PageHeader'
import { ResultCard } from '@/components/ResultCard'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  CheckError,
  getLabel,
  getLabels,
  type LabelEntry,
  type ResultCardData,
  type Status,
} from '@/lib/api'
import type { PageProps } from '@/lib/pages'

const FUKUSHIMA = 16689
const GROUPS: { status: Status; name: string }[] = [
  { status: 'fail', name: 'Wrong' },
  { status: 'warning', name: 'Only when strong' },
  { status: 'unsure', name: 'Unclear' },
  { status: 'ok', name: 'Holds' },
]
const message = (error: unknown) =>
  error instanceof CheckError ? error.message : 'Something went wrong. Please try again.'
const capital = (text: string) => text[0].toUpperCase() + text.slice(1)

export function LabelPage({ task, go }: PageProps) {
  const [labels, setLabels] = useState<LabelEntry[] | null>(null)
  const [listError, setListError] = useState('')
  const [cardError, setCardError] = useState('')
  const [group, setGroup] = useState<Status | null>('fail')
  const [query, setQuery] = useState('')
  // A new object on every click, so that clicking a label again retries it.
  const [choice, choose] = useState({ id: FUKUSHIMA, auto: true })
  const chosen = choice.id
  const [card, setCard] = useState<{ id: number; data: ResultCardData } | null>(null)

  const showExample = useEffectEvent(() => {
    setGroup('fail')
    setQuery('')
    choose({ id: FUKUSHIMA, auto: true })
  })
  const showWord = useEffectEvent((word: string) => {
    setGroup(null)
    setQuery(word)
  })
  useEffect(() => {
    if (task?.example) showExample()
    if (task?.word) showWord(task.word)
  }, [task])

  useEffect(() => {
    getLabels().then(setLabels, (e) => setListError(message(e)))
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    getLabel(choice.id, choice.auto, controller.signal).then(
      (data) => {
        setCard({ id: choice.id, data })
        setCardError('')
      },
      (e) => controller.signal.aborted || setCardError(message(e)),
    )
    return () => controller.abort()
  }, [choice])

  const shown = useMemo(() => {
    const word = query.trim().toLowerCase()
    return (labels ?? []).filter(
      (l) => (group === null || l.status === group) && l.word.includes(word),
    )
  }, [labels, group, query])
  const current = labels?.find((l) => l.id === card?.id)

  return (
    <>
      <PageHeader title="Is this label right?">
        Each label says that one feature inside GPT-2 fires on one specific word. See whether that
        word is really in the text the feature fired on.
      </PageHeader>
      <div className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="label-search">Find a word</Label>
          <Input
            id="label-search"
            type="search"
            autoComplete="off"
            value={query}
            className="h-11 text-base"
            onChange={(event) => {
              setQuery(event.target.value)
              setGroup(null) // a search covers all labels
            }}
          />
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by verdict">
          {[{ status: null, name: 'All' }, ...GROUPS].map(({ status, name }) => (
            <Button
              key={name}
              variant={group === status ? 'default' : 'outline'}
              aria-pressed={group === status}
              className="h-11 px-3"
              onClick={() => setGroup(status)}
            >
              {name}
              <span className="tabular-nums opacity-75">
                {labels?.filter((l) => status === null || l.status === status).length ?? ''}
              </span>
            </Button>
          ))}
        </div>
        <ul className="m-0 h-64 list-none overflow-y-auto rounded-lg border p-0" aria-label="Labels">
          {shown.map((l) => (
            <li key={l.id} className="border-b last:border-b-0">
              <button
                type="button"
                aria-current={l.id === chosen}
                className={`block min-h-11 w-full px-4 py-2.5 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset ${
                  l.id === chosen ? 'bg-muted font-semibold' : 'hover:bg-muted'
                }`}
                onClick={() => choose({ id: l.id, auto: false })}
              >
                {capital(l.label)}
              </button>
            </li>
          ))}
          {labels && shown.length === 0 && (
            <li className="p-4 text-muted-foreground">
              No label here names that word. We checked {labels.length} labels, not all features.
            </li>
          )}
        </ul>
        {(listError || cardError) && <ErrorNote>{listError || cardError}</ErrorNote>}
        <p role="status" className="sr-only">
          {card && current && `${capital(current.label)}: ${card.data.verdict}`}
        </p>
        {card && current && (
          <section aria-label="Result" className="space-y-3 pt-4">
            <p className="text-lg">
              Label: <strong>{capital(current.label)}</strong>
            </p>
            <ResultCard
              key={card.id}
              card={card.data}
              go={go}
              facts={{ check: 'label', feature: card.id }}
            />
          </section>
        )}
        <p className="max-w-prose text-sm text-muted-foreground">
          This is a lookup of finished checks, not a live test. The {labels?.length ?? 926} labels come
          from Neuronpedia’s public export (GPT-2 small, layer 8, 8-res-jb) and were written by
          GPT-3.5. The snippets are the ones Neuronpedia recorded, not a random sample of text.
        </p>
      </div>
    </>
  )
}
