import { app } from '@/lib/app'

const { shuffles, alpha, strong_auc } = app.split
const limit = strong_auc.toFixed(2)

/** The method in plain words. The exact settings are in the methods paragraph of each result. */
const STEPS = [
  {
    title: 'A classifier learns the difference',
    text: 'We train a simple text classifier on four fifths of your texts, with their member and non-member labels. It only sees which words occur and how often. It never sees the model you want to attack.',
  },
  {
    title: 'It guesses the texts it has not seen',
    text: 'It then rates how much each remaining text looks like a member. This is done five times, so every text is rated once. The AUC says how well the guesses separate the groups: 0.50 is chance, 1.00 is perfect.',
  },
  {
    title: 'We compare that with pure chance',
    text: `We shuffle the labels ${shuffles} times and repeat both steps each time. The p-value says how often a result this good comes up when the labels mean nothing.`,
  },
  {
    title: 'Fixed rules give the verdict',
    text: `If p is above ${alpha}, we report no clear shift. Otherwise the split fails at an AUC of ${limit} or more, and below that we report a small shift. The limit of ${limit} is our own choice, not a standard.`,
  },
]

export function SplitMethod() {
  return (
    <section aria-labelledby="split-method" className="border-t pt-8">
      <h2 id="split-method" className="font-heading text-2xl leading-tight">
        How the check works
      </h2>
      <ol className="mt-5 grid gap-x-10 gap-y-6 sm:grid-cols-2">
        {STEPS.map(({ title, text }, i) => (
          <li key={title}>
            <h3 className="font-semibold">
              {i + 1}. {title}
            </h3>
            <p className="mt-1 text-muted-foreground">{text}</p>
          </li>
        ))}
      </ol>
      <p className="mt-6 max-w-prose">
        <strong>What it cannot see:</strong> differences other than word use, such as word order. So
        “no clear shift” does not prove that a split is fair. No language model is involved.
      </p>
    </section>
  )
}
