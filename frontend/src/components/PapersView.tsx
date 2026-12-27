import { Check, ExternalLink, Minus } from 'lucide-react'
import type { ComparedPaper } from '@/lib/api'

function Paper({ paper }: { paper: ComparedPaper }) {
  const same = paper.points.filter((p) => p.same).length
  return (
    <li className="border-t pt-6 first:border-t-0 first:pt-0">
      <h4 className="font-semibold">
        <a
          href={paper.url}
          target="_blank"
          rel="noreferrer"
          className="text-primary underline underline-offset-4"
        >
          {paper.title}
          <ExternalLink className="ml-1 inline size-4 align-[-2px]" aria-label="(opens a new tab)" />
        </a>
      </h4>
      <p className="mt-1 text-sm text-muted-foreground">
        {[paper.authors, paper.year, paper.full_text ? 'full text compared' : 'abstract compared']
          .filter(Boolean)
          .join(', ')}
      </p>
      {paper.quotes.length === 0 ? (
        <p className="mt-3 text-sm">
          We could not verify a quote from this paper, so we do not show how it compares.
        </p>
      ) : (
        <>
          {paper.quotes.map((quote) => (
            <figure key={quote.text} className="m-0 mt-3 border-l-4 border-primary bg-muted p-4">
              <blockquote className="m-0 break-words">“{quote.text}”</blockquote>
              <figcaption className="mt-1 text-sm text-muted-foreground">{quote.section}</figcaption>
            </figure>
          ))}
          <details className="mt-3">
            <summary className="cursor-pointer font-medium">
              Covers {same} of {paper.points.length} points of your idea
            </summary>
            <dl className="mt-2 space-y-2 text-sm">
              {paper.points.map((point) => (
                <div key={point.name}>
                  <dt className="flex items-center gap-1.5 font-semibold">
                    {point.same ? (
                      <Check className="size-4 text-primary" aria-hidden />
                    ) : (
                      <Minus className="size-4 text-muted-foreground" aria-hidden />
                    )}
                    {point.name}: {point.same ? 'covered' : 'different'}
                  </dt>
                  <dd className="m-0 pl-5.5">{point.text}</dd>
                </div>
              ))}
            </dl>
          </details>
          {paper.open && (
            <p className="mt-2 text-sm">
              <strong className="font-semibold">Still open:</strong> {paper.open}
            </p>
          )}
        </>
      )}
    </li>
  )
}

/** The closest papers. Every quote was found word for word in the paper by code. */
export function PapersView({ papers }: { papers: ComparedPaper[] }) {
  return (
    <div>
      <h3 className="font-semibold">Closest papers</h3>
      <p className="mt-1 mb-5 max-w-prose text-sm text-muted-foreground">
        A language model compared them with your idea. Code checked that every quote is in the paper
        word for word.
      </p>
      <ul className="m-0 list-none space-y-6 p-0">
        {papers.map((paper) => (
          <Paper key={paper.url} paper={paper} />
        ))}
      </ul>
    </div>
  )
}
