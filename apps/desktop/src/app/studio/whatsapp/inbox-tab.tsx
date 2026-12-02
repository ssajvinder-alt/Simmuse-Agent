import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { notifyError } from '@/store/notifications'

import { getInbox, getThread, keys, sendReply } from './api'
import { CONSENT_TONE, formatWindow, windowRemainingMs } from './model'
import { formatDateTime, Notice, Pill } from './shared'
import { S } from './strings'

const I = S.inbox

export function InboxTab() {
  const [phone, setPhone] = useState<null | string>(null)
  const threads = useQuery({ queryFn: getInbox, queryKey: keys.inbox, refetchInterval: 8_000 })

  if (threads.data && threads.data.length === 0) {
    return <EmptyState description={I.emptyHint} title={I.empty} />
  }

  return (
    <div className="grid min-h-96 gap-3 md:grid-cols-[16rem_1fr]">
      <ul className="grid content-start gap-0.5">
        {threads.data?.map(t => (
          <li key={t.phone}>
            <button
              className={cn(
                'grid w-full gap-0.5 rounded px-2 py-1.5 text-left text-xs hover:bg-(--chrome-action-hover)',
                phone === t.phone && 'bg-(--chrome-action-hover)'
              )}
              onClick={() => setPhone(t.phone)}
              type="button"
            >
              <span className="flex items-center gap-1.5">
                <span className="truncate font-medium text-foreground">{t.name || `+${t.phone}`}</span>
                {t.unread ? <span className="size-1.5 shrink-0 rounded-full bg-primary" title={`${t.unread}`} /> : null}
              </span>
              <span className="truncate text-muted-foreground">{t.last_body}</span>
            </button>
          </li>
        ))}
      </ul>
      {phone ? <Thread key={phone} phone={phone} /> : <EmptyState title={I.pick} />}
    </div>
  )
}

function Thread({ phone }: { phone: string }) {
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const thread = useQuery({ queryFn: () => getThread(phone), queryKey: keys.thread(phone), refetchInterval: 8_000 })

  const reply = useMutation({
    mutationFn: () => sendReply(phone, text),
    onError: error => notifyError(error, I.send),
    onSuccess: async () => {
      setText('')
      await queryClient.invalidateQueries({ queryKey: keys.root })
    }
  })

  const contact = thread.data?.contact
  const left = windowRemainingMs(contact?.last_inbound_at, Date.now())

  return (
    <div className="grid min-h-0 grid-rows-[1fr_auto] gap-2">
      <div className="grid content-start gap-1.5 overflow-y-auto">
        {contact ? (
          <p className="flex items-center gap-2 text-xs text-muted-foreground">
            +{contact.phone}
            <Pill tone={CONSENT_TONE[contact.consent_status]}>{S.consent[contact.consent_status]}</Pill>
          </p>
        ) : null}
        {thread.data?.messages.map(m => (
          <div
            className={cn(
              'max-w-[75%] rounded px-2.5 py-1.5 text-xs',
              m.direction === 'out' ? 'ml-auto bg-primary/10' : 'bg-foreground/5'
            )}
            key={m.id}
          >
            <p className="whitespace-pre-wrap text-foreground">{m.body}</p>
            <p className="mt-0.5 text-[0.62rem] text-muted-foreground">{formatDateTime(m.at)}</p>
          </div>
        ))}
      </div>
      {left > 0 ? (
        <div className="grid gap-1.5">
          <p className="text-[0.7rem] text-muted-foreground">{I.windowOpen(formatWindow(left))}</p>
          <Textarea className="h-16" onChange={e => setText(e.target.value)} placeholder={I.placeholder} value={text} />
          <Button
            className="justify-self-end"
            disabled={!text.trim() || reply.isPending}
            onClick={() => reply.mutate()}
            size="sm"
          >
            {I.send}
          </Button>
        </div>
      ) : (
        <Notice tone="warn">{I.windowClosed}</Notice>
      )}
    </div>
  )
}
