import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { Field } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { notifyError } from '@/store/notifications'

import { getContacts, keys, recordOptIn, recordOptOut } from './api'
import { ImportDialog } from './import-dialog'
import { CONSENT_TONE } from './model'
import { formatDate, Pill } from './shared'
import { S } from './strings'
import type { Contact } from './types'

const C = S.contacts
const ALL = 'all'

export function ContactsTab() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [consent, setConsent] = useState(ALL)
  const [importing, setImporting] = useState(false)
  const [recording, setRecording] = useState(false)
  const [optingOut, setOptingOut] = useState<Contact | null>(null)
  const query = { consent: consent === ALL ? '' : consent, search }

  const contacts = useQuery({ queryFn: () => getContacts(query), queryKey: keys.contacts(query) })
  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.root })

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          aria-label={C.search}
          className="h-8 w-56"
          onChange={e => setSearch(e.target.value)}
          placeholder={C.search}
          value={search}
        />
        <Select onValueChange={setConsent} value={consent}>
          <SelectTrigger aria-label={C.all} className="h-8 w-44">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>{C.all}</SelectItem>
            {(['opted_in', 'none', 'opted_out'] as const).map(state => (
              <SelectItem key={state} value={state}>
                {S.consent[state]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <div className="ml-auto flex gap-2">
          <Button onClick={() => setRecording(true)} size="sm" variant="outline">
            {C.addOptIn}
          </Button>
          <Button onClick={() => setImporting(true)} size="sm">
            {C.import}
          </Button>
        </div>
      </div>

      {contacts.data && contacts.data.items.length === 0 ? (
        <EmptyState description={C.emptyHint} title={C.empty} />
      ) : (
        <ul className="grid">
          {contacts.data?.items.map(contact => (
            <li
              className="flex items-center gap-3 rounded px-2 py-1.5 text-xs hover:bg-(--chrome-action-hover)"
              key={contact.id}
            >
              <span className="w-32 shrink-0 truncate font-mono text-muted-foreground">+{contact.phone}</span>
              <span className="min-w-0 flex-1 truncate text-foreground">
                {contact.name || '—'}
                {contact.tags.length ? (
                  <span className="ml-2 text-muted-foreground">{contact.tags.join(', ')}</span>
                ) : null}
              </span>
              <Pill tone={CONSENT_TONE[contact.consent_status]}>{S.consent[contact.consent_status]}</Pill>
              <span className="hidden w-48 truncate text-muted-foreground md:block">
                {contact.consent_status === 'opted_in'
                  ? C.since(formatDate(contact.consent_at), contact.consent_source)
                  : ''}
              </span>
              {contact.consent_status === 'opted_in' ? (
                <Button onClick={() => setOptingOut(contact)} size="xs" variant="text">
                  {C.optOut}
                </Button>
              ) : (
                <span className="w-12" />
              )}
            </li>
          ))}
        </ul>
      )}

      {importing ? <ImportDialog onClose={() => setImporting(false)} /> : null}
      {recording ? <OptInDialog onClose={() => setRecording(false)} onSaved={refresh} /> : null}
      <ConfirmDialog
        confirmLabel={C.optOut}
        description={C.optOutBody}
        destructive
        onClose={() => setOptingOut(null)}
        onConfirm={async () => {
          if (optingOut) {
            await recordOptOut(optingOut.phone)
            await refresh()
          }
        }}
        open={optingOut !== null}
        title={C.optOutTitle}
      />
    </div>
  )
}

function OptInDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => unknown }) {
  const [form, setForm] = useState({ evidence: '', name: '', phone: '', source: '' })
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm(f => ({ ...f, [key]: e.target.value }))

  const save = useMutation({
    mutationFn: () => recordOptIn(form),
    onError: error => notifyError(error, C.optInTitle),
    onSuccess: async () => {
      await onSaved()
      onClose()
    }
  })

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{C.optInTitle}</DialogTitle>
          <DialogDescription>{C.optInHint}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <Field htmlFor="wa-oi-phone" label={C.phone}>
            <Input id="wa-oi-phone" onChange={set('phone')} value={form.phone} />
          </Field>
          <Field htmlFor="wa-oi-name" label={C.name}>
            <Input id="wa-oi-name" onChange={set('name')} value={form.name} />
          </Field>
          <Field htmlFor="wa-oi-source" label={C.source}>
            <Input
              id="wa-oi-source"
              onChange={set('source')}
              placeholder={C.consentSourcePlaceholder}
              value={form.source}
            />
          </Field>
          <Field htmlFor="wa-oi-evidence" label={C.evidence}>
            <Input id="wa-oi-evidence" onChange={set('evidence')} value={form.evidence} />
          </Field>
        </div>
        <DialogFooter>
          <Button onClick={onClose} variant="ghost">
            {C.cancel}
          </Button>
          <Button disabled={!form.phone.trim() || !form.source.trim() || save.isPending} onClick={() => save.mutate()}>
            {C.save}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
