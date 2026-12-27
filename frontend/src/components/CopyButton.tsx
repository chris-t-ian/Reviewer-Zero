import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setState('copied')
    } catch {
      setState('failed')
    }
    setTimeout(() => setState('idle'), 4000)
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <Button type="button" variant="outline" onClick={copy} className="h-11 px-4">
        {state === 'copied' ? <Check aria-hidden /> : <Copy aria-hidden />}
        {label}
      </Button>
      <span role="status" className="text-sm">
        {state === 'copied' && 'Copied'}
        {state === 'failed' && 'Copying is blocked here. Select the text instead.'}
      </span>
    </div>
  )
}
