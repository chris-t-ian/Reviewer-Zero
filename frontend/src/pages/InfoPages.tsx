import { useEffect, useState, type ReactNode } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { PageHeader } from '@/components/PageHeader'
import { getOperator, type Operator } from '@/lib/api'
import { app } from '@/lib/app'
import type { InfoName } from '@/lib/pages'

/** Something only the operator can fill in. It is marked, so that it cannot be overlooked. */
const Gap = ({ children }: { children: string }) => (
  <mark className="rounded border border-dashed border-foreground/50 bg-muted px-1 text-foreground">[{children}]</mark>
)

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="max-w-prose space-y-3">
      <h2 className="font-heading text-2xl leading-tight">{title}</h2>
      {children}
    </section>
  )
}

const Bullets = ({ children }: { children: ReactNode }) => (
  <ul className="list-disc space-y-2 pl-5">{children}</ul>
)

const Out = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} className="text-primary underline underline-offset-4">
    {children}
  </a>
)

const Draft = () => (
  <p className="max-w-prose rounded-lg bg-muted p-4 text-sm">
    <strong>Draft.</strong> This text has not had a legal review yet. Missing parts are marked in
    [brackets].
  </p>
)

/** undefined while loading, null if it could not be loaded. */
type Loaded = Operator | null | undefined

function Contact({ operator }: { operator: Loaded }) {
  if (operator === undefined) return <p role="status">Loading…</p>
  if (operator === null)
    return <ErrorNote>The contact details could not be loaded. Please reload the page.</ErrorNote>
  return (
    <address className="whitespace-pre-line not-italic">
      {operator.name ?? <Gap>Name</Gap>}
      {'\n'}
      {operator.address ?? <Gap>Street, postcode, city, country</Gap>}
      {'\n'}
      {operator.email ? (
        <Out href={`mailto:${operator.email}`}>{operator.email}</Out>
      ) : (
        <Gap>Email address</Gap>
      )}
    </address>
  )
}

function About() {
  return (
    <>
      <PageHeader title={`About ${app.name}`}>
        {app.name} helps ML security and privacy researchers find weak spots in an idea, a plan or a
        test set before others do.
      </PageHeader>
      <Section title="How it works">
        <Bullets>
          <li>Each check follows fixed steps and ends in a result with a suggested next step.</li>
          <li>Code computes the numbers and the verdict on your test data. A language model has no say in them.</li>
          <li>
            Language models pick the check, write the plans and search queries, compare your idea with
            papers and answer questions.
          </li>
          <li>Code checks every quote on a result card against the paper. Chat answers are not checked.</li>
        </Bullets>
      </Section>
      <Section title="What it can’t do">
        <Bullets>
          <li>It can miss papers and misjudge them. The prior work check is still a preview.</li>
          <li>
            It compares your idea with selected passages of a paper, and only if arXiv has the paper’s
            LaTeX source. Otherwise it uses the abstract.
          </li>
          <li>The label check looks up finished results for 926 labels. It is not a live test.</li>
        </Bullets>
      </Section>
      <Section title="Sources">
        <Bullets>
          <li>
            Papers: <Out href="https://arxiv.org">arXiv</Out> and{' '}
            <Out href="https://openalex.org">OpenAlex</Out>. Thank you to arXiv for use of its open
            access interoperability.
          </li>
          <li>
            Feature labels: the public export of <Out href="https://www.neuronpedia.org">Neuronpedia</Out>.
          </li>
          <li>
            Example test data: excerpts from Project Gutenberg books, split as in the{' '}
            <Out href="https://github.com/ethz-spylab/Blind-MIA">Blind-MIA</Out> benchmarks.
          </li>
        </Bullets>
      </Section>
    </>
  )
}

function Privacy({ operator }: { operator: Loaded }) {
  return (
    <>
      <PageHeader title="Privacy notice">
        What happens to the things you enter here, and what we keep.
      </PageHeader>
      <Draft />
      <Section title="Who is responsible">
        <Contact operator={operator} />
      </Section>
      <Section title="What you enter">
        <Bullets>
          <li>
            <strong>Test data:</strong> your texts are held in memory for the check and deleted when it
            ends. They and the telling words never reach a language model or a log.
          </li>
          <li>
            <strong>What you type:</strong> your request on the start page, your ideas, change requests
            and chat messages go to language models. A chat message is sent together with the
            conversation and the result you ask about. For test data, that is only the numbers, so
            please don’t paste your texts into the chat. We don’t store any of this.
          </li>
          <li>
            <strong>Prior work:</strong> a language model turns your idea into search queries, which you
            can edit. They go to arXiv and OpenAlex, and back to the language model if it has to search
            again. We don’t store them, but arXiv and OpenAlex may. We do keep passages of
            the papers we read, without any link to you or your idea.
          </li>
          <li>
            <strong>Feedback:</strong> we store your answer to “Was this useful?”, the check, the day
            and your comment if you write one, for <Gap>how long</Gap>. Please don’t put personal data
            in it.
          </li>
        </Bullets>
      </Section>
      <Section title="Who runs the language models">
        <p>
          We reach the models through OpenRouter. They run at DeepInfra, Parasail, Amazon Bedrock and
          Google Vertex, which OpenRouter lists as keeping no data. <Gap>What OpenRouter itself keeps</Gap>
        </p>
      </Section>
      <Section title="Your visit">
        <Bullets>
          <li>We count how often each check runs per day, without any link to you.</li>
          <li>
            To limit use per visitor, the app keeps a scrambled form of your IP address in memory. It
            can’t be linked from one day to the next.
          </li>
          <li>
            Our host, Railway, runs the app in Amsterdam. Its request log holds IP addresses, browser
            types, the addresses of the pages called and times, for <Gap>how long, probably 7 days</Gap>.
          </li>
          <li>There are no cookies, no ads and no tracking.</li>
        </Bullets>
      </Section>
      <Section title="Legal basis and transfers">
        <p>
          <Gap>Legal basis for each use of data</Gap> <Gap>Contracts with the services named above, and transfers outside the EU</Gap>
        </p>
      </Section>
      <Section title="Your rights">
        <p>
          You can ask us what data we hold about you, and have it corrected or deleted. You can also
          object to its use, or complain to a data protection authority: <Gap>responsible authority</Gap>.
          Feedback is stored without your name, so we may need its day and wording to find it.
        </p>
      </Section>
      <p className="text-sm text-muted-foreground">
        Last changed: <Gap>date</Gap>
      </p>
    </>
  )
}

function Terms() {
  return (
    <>
      <PageHeader title="Terms of use">The rules for using {app.name}.</PageHeader>
      <Draft />
      <Section title="What you can expect">
        <Bullets>
          <li>{app.name} is free and a research prototype. It may change, pause or end at any time.</li>
          <li>Results can be wrong or incomplete. Check them yourself before you rely on them.</li>
          <li>There are limits per visitor and per day, so that everyone gets a turn.</li>
        </Bullets>
      </Section>
      <Section title="What we ask of you">
        <Bullets>
          <li>Only upload texts that you are allowed to use.</li>
          <li>Don’t enter personal data or secrets.</li>
          <li>Don’t try to get around the limits or to disrupt the app.</li>
        </Bullets>
      </Section>
      <Section title="Your work stays yours">
        <p>We claim no rights to your ideas, your data or the results you get.</p>
      </Section>
      <Section title="Liability and applicable law">
        <p>
          <Gap>Limits of liability</Gap> <Gap>Applicable law</Gap>
        </p>
      </Section>
      <p className="text-sm text-muted-foreground">
        Last changed: <Gap>date</Gap>
      </p>
    </>
  )
}

function Legal({ operator }: { operator: Loaded }) {
  return (
    <>
      <PageHeader title="Legal notice">Who runs {app.name}, and how to reach us.</PageHeader>
      <Draft />
      <Section title="Operator and contact">
        <Contact operator={operator} />
        <p>The operator is also responsible for the content.</p>
      </Section>
      <Section title="Links">
        <p>
          We link to papers and websites of others. Their operators are responsible for what they
          show.
        </p>
      </Section>
    </>
  )
}

const PAGES: Record<InfoName, (props: { operator: Loaded }) => ReactNode> = {
  about: About,
  privacy: Privacy,
  terms: Terms,
  legal: Legal,
}

export function InfoPage({ name }: { name: InfoName }) {
  const Page = PAGES[name]
  const [operator, setOperator] = useState<Loaded>()
  useEffect(() => {
    getOperator().then(setOperator, () => setOperator(null))
  }, [])
  return (
    <div className="space-y-10">
      <Page operator={operator} />
    </div>
  )
}
