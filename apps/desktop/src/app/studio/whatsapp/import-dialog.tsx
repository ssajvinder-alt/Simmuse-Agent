import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog'
import { Field, FieldHint } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { notifyError } from '@/store/notifications'

import { importContacts, keys } from './api'
import { importBlocker, inspectCsv } from './model'
import { Notice } from './shared'
import { S } from './strings'
import type { ImportReport } from './types'

const C = S.contacts

/** CSV import. Rows become opted-in only when the operator names a consent source AND ticks the
 *  attestation; otherwise they are stored as no-consent contacts the backend will never message. */
export function ImportDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient()
  const [csv, setCsv] = useState('')
  const [source, setSource] = useState('')
  const [attest, setAttest] = useState(false)
  const [listName, setListName] = useState('')
  const [report, setReport] = useState<ImportReport | null>(null)

  const inspection = useMemo(() => inspectCsv(csv), [csv])
  const blocker = csv.trim() ? importBlocker(inspection, { attest, source }) : 'no-phone-column'

  const run = useMutation({
    mutationFn: () => importContacts({ attest_consent: attest, consent_source: source, csv, list_name: listName }),
    onError: error => notifyError(error, C.importTitle),
    onSuccess: result => {
      setReport(result)
      void queryClient.invalidateQueries({ queryKey: keys.root })
    }
  })

  const pickFile = async (file: File | undefined) => {
    if (file) {
      setCsv(await file.text())
    }
  }

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{C.importTitle}</DialogTitle>
          <DialogDescription>{C.importHint}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <Field htmlFor="wa-csv-file" label={C.pickFile}>
            <Input
              accept=".csv,text/csv"
              id="wa-csv-file"
              onChange={e => void pickFile(e.target.files?.[0])}
              type="file"
            />
          </Field>
          <Field htmlFor="wa-csv-text" label={C.orPaste}>
            <Textarea
              className="h-24 font-mono text-xs"
              id="wa-csv-text"
              onChange={e => setCsv(e.target.value)}
              value={csv}
            />
          </Field>
          {csv.trim() && blocker === 'no-phone-column' ? <Notice tone="bad">{C.noPhone}</Notice> : null}
          <Field htmlFor="wa-csv-source" label={C.consentSource} optional optionalLabel="">
            <Input
              id="wa-csv-source"
              onChange={e => setSource(e.target.value)}
              placeholder={C.consentSourcePlaceholder}
              value={source}
            />
          </Field>
          <label className="flex items-start gap-2 text-xs text-foreground">
            <input checked={attest} className="mt-0.5" onChange={e => setAttest(e.target.checked)} type="checkbox" />
            <span>{C.attest}</span>
          </label>
          {blocker === 'attest-needs-source' ? <FieldHint error>{C.attestNeedsSource}</FieldHint> : null}
          {!attest ? <Notice tone="warn">{C.noConsentNote}</Notice> : null}
          <Field htmlFor="wa-csv-list" label={C.listName}>
            <Input id="wa-csv-list" onChange={e => setListName(e.target.value)} value={listName} />
          </Field>
          {report ? (
            <Notice>
              {C.result(report)} {report.invalid.length ? C.invalidRows(report.invalid.length) : ''}
            </Notice>
          ) : null}
        </div>
        <DialogFooter>
          <Button onClick={onClose} variant="ghost">
            {report ? 'Done' : C.cancel}
          </Button>
          <Button disabled={Boolean(blocker) || run.isPending || Boolean(report)} onClick={() => run.mutate()}>
            {C.run}
            {inspection.rows ? ` (${inspection.rows})` : ''}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
