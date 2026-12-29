import { FileText, LockKeyhole, Upload } from 'lucide-react'
import { useId, useState, type DragEvent } from 'react'
import { FieldError } from '@/components/FieldError'
import { TermsLine } from '@/components/TermsLine'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { app } from '@/lib/app'

interface Props {
  busy: boolean
  onCheck: (file: File, columns: { text: string; member: string }) => void
  onExample: () => void
}

const fileSize = (bytes: number) =>
  bytes < 100_000 ? `${Math.ceil(bytes / 1000)} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`

/** The only way in for split texts. */
export function UploadForm({ busy, onCheck, onExample }: Props) {
  const id = useId()
  const [file, setFile] = useState<File | null>(null)
  const [columns, setColumns] = useState({ text: '', member: '' })
  const [over, setOver] = useState(false)
  const tooLarge = file !== null && file.size > app.split.max_upload_mb * 1_000_000

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    if (!busy && event.dataTransfer.files[0]) setFile(event.dataTransfer.files[0])
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (file && !tooLarge) onCheck(file, columns)
      }}
      className="space-y-5"
    >
      <div>
        <label
          htmlFor={`${id}-file`}
          onDragOver={(event) => {
            event.preventDefault()
            setOver(true)
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
          className={`flex min-h-32 cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed p-5 text-center has-focus-visible:border-ring has-focus-visible:ring-3 has-focus-visible:ring-ring/50 ${
            over ? 'border-primary bg-muted' : 'border-input hover:bg-muted'
          }`}
        >
          <input
            id={`${id}-file`}
            type="file"
            accept=".csv,.tsv,.jsonl,.ndjson,.txt"
            disabled={busy}
            aria-describedby={`${id}-format`}
            className="sr-only"
            // Choosing a corrected file with the same name must count as a change.
            onClick={(event) => (event.currentTarget.value = '')}
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          {file ? (
            <span className="flex items-center gap-2 font-semibold break-all">
              <FileText className="size-5 shrink-0" aria-hidden />
              {file.name} ({fileSize(file.size)})
            </span>
          ) : (
            <span className="flex items-center gap-2 font-semibold">
              <Upload className="size-5" aria-hidden />
              Choose a CSV or JSONL file
            </span>
          )}
          <span className="text-sm text-muted-foreground">
            {file ? 'Click to choose another one' : 'or drop it here'}
          </span>
        </label>
        {tooLarge && (
          <FieldError>
            This file is larger than {app.split.max_upload_mb} MB. Upload a random sample of it.
          </FieldError>
        )}
        <p id={`${id}-format`} className="mt-2 text-sm text-muted-foreground">
          One row per text, with a <code>text</code> column and a <code>member</code> column (yes or
          no). At least {app.split.min_per_group} members and {app.split.min_per_group} non-members.
          Published texts that mention people are fine. Don't upload private, confidential or sensitive
          data.
        </p>
      </div>

      <details>
        <summary className="cursor-pointer text-sm font-medium">
          My columns have other names
        </summary>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {(['text', 'member'] as const).map((key) => (
            <div key={key} className="space-y-1.5">
              <Label htmlFor={`${id}-${key}`}>
                {key === 'text' ? 'Text column' : 'Member column'}
              </Label>
              <Input
                id={`${id}-${key}`}
                value={columns[key]}
                placeholder={key}
                disabled={busy}
                className="h-11 text-base"
                onChange={(event) => setColumns({ ...columns, [key]: event.target.value })}
              />
            </div>
          ))}
        </div>
      </details>

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          disabled={busy || !file || tooLarge}
          aria-describedby={`${id}-terms`}
          className="h-11 px-5 text-base"
        >
          Check my split
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={onExample}
          className="h-11 px-5 text-base"
        >
          Try it with Gutenberg books
        </Button>
        <div className="flex-1 basis-72">
          <TermsLine id={`${id}-terms`} />
        </div>
      </div>
      <p className="flex max-w-prose gap-2 text-sm">
        <LockKeyhole className="mt-0.5 size-4 shrink-0" aria-hidden />
        Your texts never reach a language model or a log. They are held in memory for the check and
        deleted when it ends.
      </p>
    </form>
  )
}
