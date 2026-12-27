/** The real AUC against the AUCs of shuffled labels, drawn as dots on one axis. */
export function ShufflePlot({ real, shuffled }: { real: number; shuffled: number[] }) {
  const low = Math.min(0.4, real, ...shuffled) - 0.02
  const x = (auc: number) => ((auc - low) / (1.02 - low)) * 100
  const bins = new Map<number, number>()
  const dots = [...shuffled]
    .sort((a, b) => a - b)
    .map((auc) => {
      const bin = Math.round(auc * 100)
      const level = bins.get(bin) ?? 0
      bins.set(bin, level + 1)
      return { bin, level }
    })
  const tallest = Math.max(...bins.values())
  const height = 72
  const beyond = shuffled.filter((auc) => auc >= real).length
  const labelSide = x(real) > 70 ? 'right-full mr-2 text-right' : 'left-full ml-2'

  return (
    <figure className="m-0">
      <figcaption className="mb-3 text-sm text-muted-foreground">
        {beyond === 0
          ? `Your split scores higher than all ${shuffled.length} shuffled labellings.`
          : `${beyond} of ${shuffled.length} shuffled labellings score as high as your split.`}
      </figcaption>
      <div className="relative border-b border-foreground/40" style={{ height }} aria-hidden>
        {dots.map(({ bin, level }, i) => (
          <span
            key={i}
            className="absolute size-1.5 -translate-x-1/2 rounded-full bg-muted-foreground/60"
            style={{
              left: `${x(bin / 100)}%`,
              bottom: 2 + level * Math.min(6, (height - 14) / tallest),
            }}
          />
        ))}
        <span
          className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-primary"
          style={{ left: `${x(real)}%` }}
        >
          <span
            className={`absolute top-0 text-sm font-semibold whitespace-nowrap text-primary ${labelSide}`}
          >
            your split
          </span>
        </span>
      </div>
      <div className="relative mt-1 h-5 text-sm text-muted-foreground tabular-nums" aria-hidden>
        <span className="absolute -translate-x-1/2" style={{ left: `${x(0.5)}%` }}>
          0.50 chance
        </span>
        <span className="absolute right-0">1.00</span>
      </div>
    </figure>
  )
}
