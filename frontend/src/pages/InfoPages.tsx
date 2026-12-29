import { useEffect, useState, type ReactNode } from 'react'
import { ErrorNote } from '@/components/ErrorNote'
import { PageHeader } from '@/components/PageHeader'
import { getOperator, type Operator } from '@/lib/api'
import { app } from '@/lib/app'
import type { InfoName } from '@/lib/pages'

/** Marks a missing detail of the operator, so that it cannot be overlooked. */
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

/** A table on wide screens. On a phone, every row becomes a block with the column names in front.
    The roles keep it a table for screen readers there too. */
function DataTable({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <table role="table" className="w-full text-left align-top text-sm max-sm:block">
      <thead role="rowgroup" className="max-sm:sr-only">
        <tr role="row" className="border-b">
          {head.map((name) => (
            <th key={name} role="columnheader" scope="col" className="py-2 pr-4 font-semibold">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup" className="max-sm:block">
        {rows.map(([first, ...others]) => (
          <tr key={first} role="row" className="border-b align-top max-sm:block max-sm:py-3">
            <th role="rowheader" scope="row" className="py-2 pr-4 font-semibold max-sm:block max-sm:p-0">
              {first}
            </th>
            {others.map((text, i) => (
              <td key={head[i + 1]} role="cell" className="py-2 pr-4 max-sm:block max-sm:p-0 max-sm:pt-1.5">
                <span aria-hidden className="text-muted-foreground sm:hidden">
                  {head[i + 1]}:{' '}
                </span>
                {text}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const LastChanged = ({ children }: { children: string }) => (
  <p className="text-sm text-muted-foreground">Last changed: {children}</p>
)

// The wording of Privacy and Terms is final and comes from docs/legal-texts.md. Change it there first:
// tests/test_legal_texts.py compares the two word for word.
function Privacy({ operator }: { operator: Loaded }) {
  return (
    <>
      <PageHeader title="Privacy notice" />
      <Section title="Who is responsible">
        <Contact operator={operator} />
      </Section>
      <Section title="Your right to object">
        <p className="rounded-lg border p-4">
          <strong>
            You can object at any time to our use of your personal data, for reasons that arise from
            your particular situation (Art. 21 GDPR).
          </strong>{' '}
          An email to the address above is enough.
        </p>
      </Section>
      <Section title="What we use, why and for how long">
        <p>
          The legal basis is always Art. 6(1)(f) GDPR (legitimate interests). The table names the
          interest.
        </p>
        <DataTable
          head={['Data', 'Purpose and interest', 'Kept for']}
          rows={[
            [
              'Test data you upload',
              'Running the check you asked for',
              'In memory until the check ends',
            ],
            [
              'What you type: requests, ideas, changes, search queries, chat messages',
              'Giving you the result you asked for',
              'Not stored by the app',
            ],
            [
              'Feedback: yes or no, the check, the day, your comment',
              'Improving the app and showing that it is used',
              'Until 31 March 2027, when we delete it by hand',
            ],
            [
              'Scrambled form of your IP address',
              'Fair limits per visitor and control of costs',
              'In memory only, with a key that changes every day',
            ],
            [
              'Request log of our host: IP address, browser type, address called, time',
              'Secure and stable operation',
              '90 days, set by the host',
            ],
          ]}
        />
        <Bullets>
          <li>We also count how often each check runs per day, without any link to you.</li>
          <li>
            When you look up a feature label, its number is part of the address in the request log. The
            words you type in the label search stay in your browser.
          </li>
          <li>
            We set no cookies, store nothing on your device for tracking, and show no ads. Fonts come
            from our own server.
          </li>
        </Bullets>
      </Section>
      <Section title="Test data">
        <p>
          Your texts and the telling words never reach a language model or a log. If you ask about the
          result in the chat, the language model gets only the numbers and the verdict. Please don't
          paste your texts into the chat.
        </p>
      </Section>
      <Section title="Language models">
        <p>
          What you type on the start page, in the idea fields, as a change to a plan and in the chat goes
          to language models. A change is sent with your idea and the plan. A chat message is sent with
          the conversation and the result you ask about.
        </p>
        <Bullets>
          <li>
            We reach the models through <strong>OpenRouter, Inc.</strong> (USA). OpenRouter does not
            store prompts and answers by default. It keeps technical data about each request, such as
            time and length, and may sort requests into topics in anonymous form. It checks all requests
            for depictions of child sexual abuse, and may keep and report what it flags.
          </li>
          <li>
            The models run at <strong>DeepInfra</strong> or <strong>Parasail</strong>, and at{' '}
            <strong>Amazon Bedrock</strong> or <strong>Google Vertex AI</strong>. We only use services
            that OpenRouter lists as keeping no prompts or answers.
          </li>
          <li>These services see the address of our server, not yours.</li>
        </Bullets>
      </Section>
      <Section title="Search for prior work">
        <p>
          A language model turns your idea into search queries. They go to <strong>arXiv</strong> and{' '}
          <strong>OpenAlex</strong> (both USA) as soon as the search starts, also if you start it from
          the start page. You can edit them afterwards and search again. If the first search is not conclusive, the model gets the queries
          used so far, including your edited ones, and writes further queries.
        </p>
        <Bullets>
          <li>
            OpenAlex logs queries for 90 days. arXiv keeps request logs and names no period.
          </li>
          <li>
            We download the closest papers from arXiv to read them, so arXiv also gets their arXiv
            IDs.
          </li>
          <li>Both see the address of our server, not yours.</li>
          <li>
            We show the authors of the papers we find, and keep passages of papers we read. This
            information is public and comes from arXiv and OpenAlex. The passages are not linked to you
            or your idea. We keep them for no fixed period. Once we hold more than 1,500 papers, the
            oldest are deleted.
          </li>
        </Bullets>
      </Section>
      <Section title="Personal data in what you enter">
        <p>
          Please don't enter personal data in the text fields or the chat. Test data may include
          published texts that mention people, such as news, Wikipedia or papers, but no private,
          confidential or sensitive data. We use such data only to run the check you asked for, on the
          same legal basis as above. We don't try to identify anyone.
        </p>
      </Section>
      <Section title="Host and transfers outside the EU">
        <Bullets>
          <li>
            <strong>Railway Corporation</strong> (USA) hosts the app for us. The app runs in Amsterdam,
            but Railway stores its logs in the USA. The transfer relies on the EU-US Data Privacy
            Framework (Art. 45 GDPR), for which Railway states it is certified, and on standard
            contractual clauses (Art. 46 GDPR).
          </li>
          <li>
            <strong>OpenRouter</strong> and the model services may process requests in the USA and other
            countries. Our contract with OpenRouter includes the EU's standard contractual clauses.
          </li>
          <li>
            <strong>arXiv and OpenAlex</strong> get search queries, and arXiv also gets the IDs of the
            papers we download. Search queries are not meant to contain personal data, so please keep it
            out of your ideas.
          </li>
          <li>You can ask us for a copy of the clauses.</li>
        </Bullets>
      </Section>
      <Section title="Your rights">
        <p>
          You can ask us for access to your data (Art. 15 GDPR), and to have it corrected (Art. 16),
          deleted (Art. 17) or its use restricted (Art. 18). The right to object is described above.
        </p>
        <Bullets>
          <li>Feedback is stored without your name, so we need its day and wording to find it.</li>
          <li>Ideas and test data are not stored, so we can't look them up later.</li>
          <li>
            You can complain to a data protection authority (Art. 77 GDPR), for example where you live.
            Ours is the Berliner Beauftragte für Datenschutz und Informationsfreiheit, Alt-Moabit 59-61,
            10555 Berlin (
            <Out href="https://www.datenschutz-berlin.de/buergerinnen-und-buerger/beschwerde/einreichen-einer-beschwerde/">
              complaint form
            </Out>
            ).
          </li>
        </Bullets>
      </Section>
      <Section title="Do you have to provide data?">
        <p>
          No. But the checks can't run without the input they need, and the app can't be reached without
          an IP address. No automated decisions with legal or similar effects are made about you (Art.
          22 GDPR).
        </p>
      </Section>
      <LastChanged>29 December 2026</LastChanged>
    </>
  )
}

function Terms() {
  return (
    <>
      <PageHeader title="Terms of use" />
      <Section title="1. Who and what">
        <p>
          {app.name} is a free research prototype run by the person named in the legal notice. These
          terms apply when you use its checks or its chat. You must be at least 18 years old.
        </p>
      </Section>
      <Section title="2. What you can expect">
        <Bullets>
          <li>
            Results can be wrong or incomplete. Language models write the plans, search queries,
            comparisons and chat answers. Check results yourself before you rely on them.
          </li>
          <li>
            <strong>"Has this been done?" is a preview.</strong> It can miss papers and misjudge them. If
            it finds nothing, that does not mean your idea is new.
          </li>
          <li>
            "Is my test data fair?" looks for one kind of problem: whether text alone can tell the two
            groups apart. Passing it does not prove that your test data has no other flaws.
          </li>
          <li>"Is this label right?" looks up finished results. It is not a live test.</li>
          <li>
            There are limits per visitor and per day. The app may change, pause or end at any time, and
            you have no right to its availability.
          </li>
        </Bullets>
      </Section>
      <Section title="3. What we ask of you">
        <Bullets>
          <li>Only enter texts and data that you are allowed to use for this purpose.</li>
          <li>
            Test data may include published texts that mention people, such as news, Wikipedia or papers.
            It must not include private emails or chats, patient or customer data, confidential or
            unpublished material of others, or sensitive data such as health or religion. In text fields
            and the chat, don't enter personal or confidential data at all.
          </li>
          <li>Don't enter illegal content.</li>
          <li>
            Don't get around the limits, attack the app or disrupt it for others. If you find a security
            problem, please write to us.
          </li>
        </Bullets>
        <p>We may block access if someone seriously or repeatedly breaks these rules.</p>
      </Section>
      <Section title="4. Your work stays yours">
        <p>
          We claim no rights to your ideas, your data or your results. You may use the results for any
          purpose, including publications. Quotes from papers belong to their authors. If you send
          feedback, we may use it to improve the app and to report on its use, without naming you.
        </p>
      </Section>
      <Section title="5. Liability">
        <Bullets>
          <li>
            We are fully liable for intent and gross negligence, for injury to life, body or health, and
            wherever the law does not allow limits, such as under the German Product Liability Act.
          </li>
          <li>
            In cases of slight negligence, we are otherwise only liable if we breach an essential duty.
            That is a duty that makes proper use of the app possible in the first place and that you may
            rely on. Our liability is then limited to the damage that is typical and foreseeable.
          </li>
          <li>Beyond that, we are not liable for slight negligence.</li>
          <li>These rules also apply to people who act for us.</li>
        </Bullets>
      </Section>
      <Section title="6. Law and changes">
        <p>
          German law applies. If you are a consumer living in another country, you keep the protection of
          that country's mandatory rules. The version shown when you use the app applies. If one of these
          terms is invalid, the others stay in force.
        </p>
        <p>
          How we handle personal data is explained in the privacy notice. It is information for you, not
          part of these terms.
        </p>
      </Section>
      <LastChanged>29 December 2026</LastChanged>
    </>
  )
}

function Legal({ operator }: { operator: Loaded }) {
  return (
    <>
      <PageHeader title="Legal notice">Who runs {app.name}, and how to reach us.</PageHeader>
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
