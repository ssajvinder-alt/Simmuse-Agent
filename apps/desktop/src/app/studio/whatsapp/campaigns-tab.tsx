import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { Field } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { notifyError } from '@/store/notifications'

import {
  campaignAction,
  type CampaignDraft,
  createCampaign,
  getCampaign,
  getCampaigns,
  getLists,
  getTemplates,
  keys,
  kickSender,
  previewAudience,
  scheduleCampaign
} from './api'
import { buildSegment, CAMPAIGN_TONE, percent, startBlockers } from './model'
import { formatDateTime, Notice, Pill, Stat } from './shared'
import { S } from './strings'
import type { AudiencePreview, Campaign } from './types'

const C = S.campaigns
const EVERYONE = 'all'

export function CampaignsTab() {
  const queryClient = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [openId, setOpenId] = useState<null | number>(null)
  const [starting, setStarting] = useState<Campaign | null>(null)

  // Sends only progress while something drives the sender: this poll does it while the app is open
  // (the CLI `tick` covers the background). The backend lease makes overlapping ticks harmless.
  const campaigns = useQuery({
    queryFn: getCampaigns,
    queryKey: keys.campaigns,
    refetchInterval: 10_000
  })

  const active = (campaigns.data ?? []).some(c => c.status === 'running' || c.status === 'scheduled')
  useQuery({ enabled: active, queryFn: kickSender, queryKey: ['wa-studio', 'tick'], refetchInterval: 20_000 })

  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.root })

  const act = useMutation({
    mutationFn: (v: { action: 'cancel' | 'pause' | 'resume'; id: number }) => campaignAction(v.id, v.action),
    onError: error => notifyError(error, C.pause),
    onSuccess: refresh
  })

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between gap-2">
        {active ? <p className="text-[0.7rem] text-muted-foreground">{C.keepOpen}</p> : <span />}
        <Button onClick={() => setCreating(true)} size="sm">
          {C.create}
        </Button>
      </div>
      {campaigns.data && campaigns.data.length === 0 ? (
        <EmptyState description={C.emptyHint} title={C.empty} />
      ) : (
        <ul className="grid gap-1">
          {campaigns.data?.map(c => (
            <li className="rounded px-2 py-2 text-xs hover:bg-(--chrome-action-hover)" key={c.id}>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  className="font-medium text-foreground hover:underline"
                  onClick={() => setOpenId(openId === c.id ? null : c.id)}
                  type="button"
                >
                  {c.name}
                </button>
                <span className="text-muted-foreground">{c.template_name}</span>
                <Pill tone={CAMPAIGN_TONE[c.status]}>{c.status}</Pill>
                {c.status === 'scheduled' && c.scheduled_at ? (
                  <span className="text-muted-foreground">{formatDateTime(c.scheduled_at)}</span>
                ) : null}
                <span className="ml-auto flex gap-1">
                  {c.status === 'draft' ? (
                    <Button onClick={() => setStarting(c)} size="xs">
                      {C.start}
                    </Button>
                  ) : null}
                  {c.status === 'running' || c.status === 'scheduled' ? (
                    <Button onClick={() => act.mutate({ action: 'pause', id: c.id })} size="xs" variant="outline">
                      {C.pause}
                    </Button>
                  ) : null}
                  {c.status === 'paused' ? (
                    <Button onClick={() => act.mutate({ action: 'resume', id: c.id })} size="xs" variant="outline">
                      {C.resume}
                    </Button>
                  ) : null}
                  {['draft', 'scheduled', 'running', 'paused'].includes(c.status) ? (
                    <Button onClick={() => act.mutate({ action: 'cancel', id: c.id })} size="xs" variant="text">
                      {C.cancel}
                    </Button>
                  ) : null}
                </span>
              </div>
              {openId === c.id ? <CampaignStatsPanel id={c.id} /> : null}
            </li>
          ))}
        </ul>
      )}
      {creating ? <CampaignDialog onClose={() => setCreating(false)} onSaved={refresh} /> : null}
      <ConfirmDialog
        confirmLabel={C.start}
        description={starting ? C.confirmStartBody(starting.name) : undefined}
        onClose={() => setStarting(null)}
        onConfirm={async () => {
          if (starting) {
            await scheduleCampaign(starting.id, null)
            await refresh()
          }
        }}
        open={starting !== null}
        title={C.confirmStart}
      />
    </div>
  )
}

function CampaignStatsPanel({ id }: { id: number }) {
  const detail = useQuery({
    queryFn: () => getCampaign(id),
    queryKey: ['wa-studio', 'campaign', id],
    refetchInterval: 10_000
  })
  const s = detail.data?.stats

  if (!s) {
    return null
  }

  return (
    <div className="mt-2 grid gap-2">
      <div className="flex flex-wrap gap-5">
        <Stat label={C.stats.total} value={s.total} />
        <Stat label={C.stats.sent} value={s.sent} />
        <Stat hint={percent(s.delivery_rate)} label={C.stats.delivered} value={s.delivered} />
        <Stat hint={percent(s.read_rate)} label={C.stats.read} value={s.read} />
        <Stat hint={percent(s.reply_rate)} label={C.stats.replied} value={s.replied} />
        <Stat hint={percent(s.opt_out_rate)} label={C.stats.optOuts} value={s.opt_outs} />
        <Stat label={C.stats.failed} value={s.failed} />
        <Stat label={C.stats.skipped} value={s.skipped} />
      </div>
      {Object.keys(s.errors).length ? (
        <p className="text-muted-foreground">
          {Object.entries(s.errors)
            .map(([code, n]) => `${code}: ${n}`)
            .join(' · ')}
        </p>
      ) : null}
    </div>
  )
}

function CampaignDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => unknown }) {
  const templates = useQuery({ queryFn: getTemplates, queryKey: keys.templates })
  const lists = useQuery({ queryFn: getLists, queryKey: keys.lists })
  const approved = (templates.data ?? []).filter(t => t.status === 'APPROVED')

  const [name, setName] = useState('')
  const [templateKey, setTemplateKey] = useState('')
  const [listId, setListId] = useState(EVERYONE)
  const [tagsAny, setTagsAny] = useState('')
  const [excludeTags, setExcludeTags] = useState('')
  const [attrKey, setAttrKey] = useState('')
  const [attrValue, setAttrValue] = useState('')
  const [paramsText, setParamsText] = useState('')
  const [preview, setPreview] = useState<AudiencePreview | null>(null)

  const chosen = approved.find(t => `${t.name}/${t.language}` === templateKey)

  const draft = (): CampaignDraft => ({
    language: chosen?.language ?? 'en',
    list_id: listId === EVERYONE ? null : Number(listId),
    name,
    params: paramsText
      .split('\n')
      .map(line => line.trim())
      .filter(Boolean),
    segment: buildSegment({ attrKey, attrValue, excludeTags, tagsAny }),
    template_name: chosen?.name ?? ''
  })

  const run = useMutation({
    mutationFn: () => previewAudience(draft()),
    onError: error => notifyError(error, C.preview),
    onSuccess: setPreview
  })

  const save = useMutation({
    mutationFn: () => createCampaign(draft()),
    onError: error => notifyError(error, C.createTitle),
    onSuccess: async () => {
      await onSaved()
      onClose()
    }
  })

  const blockers = preview ? startBlockers(preview) : []

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{C.createTitle}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3">
          <Field htmlFor="wa-c-name" label={C.name}>
            <Input id="wa-c-name" onChange={e => setName(e.target.value)} value={name} />
          </Field>
          <Field htmlFor="wa-c-tpl" label={C.template}>
            {approved.length ? (
              <Select
                onValueChange={v => {
                  setTemplateKey(v)
                  setPreview(null)
                }}
                value={templateKey}
              >
                <SelectTrigger className="h-9" id="wa-c-tpl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {approved.map(t => (
                    <SelectItem key={`${t.name}/${t.language}`} value={`${t.name}/${t.language}`}>
                      {t.name} ({t.language})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <Notice tone="warn">{C.noTemplates}</Notice>
            )}
          </Field>
          <Field htmlFor="wa-c-list" label={`${C.audience}: ${C.list}`}>
            <Select
              onValueChange={v => {
                setListId(v)
                setPreview(null)
              }}
              value={listId}
            >
              <SelectTrigger className="h-9" id="wa-c-list">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={EVERYONE}>{C.allOptedIn}</SelectItem>
                {lists.data?.map(l => (
                  <SelectItem key={l.id} value={String(l.id)}>
                    {l.name} ({l.opted_in}/{l.members})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <div className="grid items-start gap-3 sm:grid-cols-2">
            <Field htmlFor="wa-c-any" label={C.tagsAny}>
              <Input
                id="wa-c-any"
                onChange={e => {
                  setTagsAny(e.target.value)
                  setPreview(null)
                }}
                value={tagsAny}
              />
            </Field>
            <Field htmlFor="wa-c-ex" label={C.excludeTags}>
              <Input
                id="wa-c-ex"
                onChange={e => {
                  setExcludeTags(e.target.value)
                  setPreview(null)
                }}
                value={excludeTags}
              />
            </Field>
            <Field htmlFor="wa-c-ak" label={C.attrKey}>
              <Input
                id="wa-c-ak"
                onChange={e => {
                  setAttrKey(e.target.value)
                  setPreview(null)
                }}
                value={attrKey}
              />
            </Field>
            <Field htmlFor="wa-c-av" label={C.attrValue}>
              <Input
                id="wa-c-av"
                onChange={e => {
                  setAttrValue(e.target.value)
                  setPreview(null)
                }}
                value={attrValue}
              />
            </Field>
          </div>
          <Field htmlFor="wa-c-params" label={C.params}>
            <Textarea
              className="h-16 font-mono text-xs"
              id="wa-c-params"
              onChange={e => {
                setParamsText(e.target.value)
                setPreview(null)
              }}
              value={paramsText}
            />
          </Field>
          {preview ? (
            <div className="grid gap-1.5">
              <Notice>{C.eligible(preview.eligible)}</Notice>
              <p className="text-[0.7rem] text-muted-foreground">
                {Object.entries(preview.excluded)
                  .filter(([, n]) => n > 0)
                  .map(([reason, n]) => `${n} ${C.excluded[reason as keyof typeof C.excluded] ?? reason}`)
                  .join(' · ')}
              </p>
              {preview.sample.map(s => (
                <p className="font-mono text-[0.68rem] text-muted-foreground" key={s.phone}>
                  +{s.phone} {s.name}: {(s.params ?? []).join(' | ') || '—'}
                </p>
              ))}
              {preview.exceeds_daily_cap ? <Notice tone="warn">{C.overCap(preview.daily_cap)}</Notice> : null}
              {blockers.map(b => (
                <Notice key={b} tone="bad">
                  {C.blockers[b as keyof typeof C.blockers]}
                </Notice>
              ))}
            </div>
          ) : null}
        </div>
        <DialogFooter>
          <Button onClick={onClose} variant="ghost">
            {S.contacts.cancel}
          </Button>
          <Button disabled={!chosen || run.isPending} onClick={() => run.mutate()} variant="outline">
            {C.preview}
          </Button>
          <Button
            disabled={!preview || blockers.length > 0 || !name.trim() || save.isPending}
            onClick={() => save.mutate()}
          >
            {C.saveDraft}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
