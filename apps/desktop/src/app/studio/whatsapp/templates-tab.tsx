import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { Field, FieldHint } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { notify, notifyError } from '@/store/notifications'

import { getTemplates, keys, saveTemplate, submitTemplate, syncTemplates, type TemplateDraft } from './api'
import { TEMPLATE_TONE } from './model'
import { Notice, Pill } from './shared'
import { S } from './strings'

const T = S.templates

export function TemplatesTab() {
  const queryClient = useQueryClient()
  const [creating, setCreating] = useState(false)
  const templates = useQuery({ queryFn: getTemplates, queryKey: keys.templates })
  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.templates })

  const sync = useMutation({
    mutationFn: syncTemplates,
    onError: error => notifyError(error, T.sync),
    onSuccess: async result => {
      notify({ kind: 'success', message: `${result.synced} template(s) synced`, title: T.sync })
      await refresh()
    }
  })

  const submit = useMutation({
    mutationFn: (t: { language: string; name: string }) => submitTemplate(t.name, t.language),
    onError: error => notifyError(error, T.submit),
    onSuccess: refresh
  })

  return (
    <div className="grid gap-3">
      <div className="flex justify-end gap-2">
        <Button disabled={sync.isPending} onClick={() => sync.mutate()} size="sm" variant="outline">
          {T.sync}
        </Button>
        <Button onClick={() => setCreating(true)} size="sm">
          {T.create}
        </Button>
      </div>
      {templates.data && templates.data.length === 0 ? (
        <EmptyState description={T.emptyHint} title={T.empty} />
      ) : (
        <ul className="grid gap-1">
          {templates.data?.map(t => {
            const body = t.components.find(c => c.type === 'BODY')?.text ?? ''

            return (
              <li
                className="grid gap-1 rounded px-2 py-2 text-xs hover:bg-(--chrome-action-hover)"
                key={`${t.name}/${t.language}`}
              >
                <div className="flex items-center gap-2">
                  <span className="font-medium text-foreground">{t.name}</span>
                  <span className="text-muted-foreground">
                    {t.language} · {t.category.toLowerCase()}
                  </span>
                  <Pill tone={TEMPLATE_TONE[t.status] ?? 'muted'}>{t.status.toLowerCase().replace('_', ' ')}</Pill>
                  {t.status === 'DRAFT' || t.status === 'REJECTED' ? (
                    <Button
                      className="ml-auto"
                      disabled={submit.isPending}
                      onClick={() => submit.mutate({ language: t.language, name: t.name })}
                      size="xs"
                      variant="outline"
                    >
                      {T.submit}
                    </Button>
                  ) : null}
                </div>
                <p className="whitespace-pre-wrap text-muted-foreground">{body}</p>
                {t.status === 'REJECTED' ? <FieldHint error>{T.rejected(t.reason)}</FieldHint> : null}
              </li>
            )
          })}
        </ul>
      )}
      {creating ? <CreateTemplateDialog onClose={() => setCreating(false)} onSaved={refresh} /> : null}
    </div>
  )
}

const EMPTY: TemplateDraft = {
  body: '',
  category: 'MARKETING',
  footer: '',
  header: '',
  language: 'en',
  name: '',
  submit: false
}

function CreateTemplateDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => unknown }) {
  const [form, setForm] = useState<TemplateDraft>(EMPTY)
  const set = <K extends keyof TemplateDraft>(key: K, value: TemplateDraft[K]) => setForm(f => ({ ...f, [key]: value }))

  const save = useMutation({
    mutationFn: () => saveTemplate(form),
    onError: error => notifyError(error, T.createTitle),
    onSuccess: async () => {
      await onSaved()
      onClose()
    }
  })

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{T.createTitle}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3">
          <div className="grid items-start gap-3 sm:grid-cols-3">
            <Field htmlFor="wa-t-name" label={T.name}>
              <Input id="wa-t-name" onChange={e => set('name', e.target.value)} value={form.name} />
            </Field>
            <Field htmlFor="wa-t-lang" label={T.language}>
              <Input id="wa-t-lang" onChange={e => set('language', e.target.value)} value={form.language} />
            </Field>
            <Field htmlFor="wa-t-cat" label={T.category}>
              <Select onValueChange={v => set('category', v)} value={form.category}>
                <SelectTrigger className="h-9" id="wa-t-cat">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {['MARKETING', 'UTILITY', 'AUTHENTICATION'].map(c => (
                    <SelectItem key={c} value={c}>
                      {c.toLowerCase()}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </div>
          <Field htmlFor="wa-t-header" label={T.header}>
            <Input id="wa-t-header" onChange={e => set('header', e.target.value)} value={form.header} />
          </Field>
          <Field htmlFor="wa-t-body" label={T.body}>
            <Textarea className="h-28" id="wa-t-body" onChange={e => set('body', e.target.value)} value={form.body} />
          </Field>
          <Field htmlFor="wa-t-footer" label={T.footer}>
            <Input id="wa-t-footer" onChange={e => set('footer', e.target.value)} value={form.footer} />
          </Field>
          {form.category === 'MARKETING' ? <Notice>{T.marketingNote}</Notice> : null}
          <label className="flex items-center gap-2 text-xs">
            <Switch checked={form.submit} onCheckedChange={v => set('submit', v)} />
            {T.submitNow}
          </label>
        </div>
        <DialogFooter>
          <Button onClick={onClose} variant="ghost">
            {S.contacts.cancel}
          </Button>
          <Button disabled={!form.name.trim() || !form.body.trim() || save.isPending} onClick={() => save.mutate()}>
            {T.save}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
