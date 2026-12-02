import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { notify, notifyError } from '@/store/notifications'

import { metaApi } from './api'
import { M } from './messages'
import type { InboxItem, MetaReply } from './types'
import { useMetaKeys } from './use-meta'

/** One reply awaiting a decision. The text is editable; "Approve and send" sends exactly what is shown. */
function PendingReply({ reply }: { reply: MetaReply }) {
  const { invalidate } = useMetaKeys()
  const [text, setText] = useState(reply.text)
  const refresh = () => void invalidate()

  const send = useMutation({
    mutationFn: () => metaApi.approveAndSend(reply.id, text),
    onSuccess: () => {
      notify({ kind: 'success', message: M.inbox.sentToast })
      refresh()
    },
    onError: error => {
      notifyError(error, M.inbox.approveSend)
      refresh()
    }
  })

  const reject = useMutation({
    mutationFn: () => metaApi.rejectReply(reply.id),
    onSuccess: refresh,
    onError: error => notifyError(error, M.inbox.reject)
  })

  return (
    <li className="flex flex-col gap-1.5 rounded-sm bg-(--ui-bg-quaternary) p-3 text-xs">
      <p className="text-(--ui-text-tertiary)">
        {reply.author_name}: {reply.original_text}
      </p>
      <Textarea onChange={e => setText(e.target.value)} rows={3} value={text} />
      <div className="flex items-center gap-2">
        <Button disabled={!text.trim() || send.isPending} onClick={() => send.mutate()} size="sm">
          {M.inbox.approveSend}
        </Button>
        <Button disabled={reject.isPending} onClick={() => reject.mutate()} size="sm" variant="ghost">
          {M.inbox.reject}
        </Button>
        {reply.origin === 'agent' && <span className="text-(--ui-text-tertiary)">{M.calendar.agentMade}</span>}
      </div>
    </li>
  )
}

function ItemRow({ item }: { item: InboxItem }) {
  const { invalidate } = useMetaKeys()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')

  const draft = useMutation({
    mutationFn: () => metaApi.draftReply(item.id, text),
    onSuccess: () => {
      setOpen(false)
      setText('')
      void invalidate()
    },
    onError: error => notifyError(error, M.inbox.saveDraft)
  })

  return (
    <li className="flex flex-col gap-1.5 rounded-sm bg-(--ui-bg-quaternary) px-3 py-2 text-xs">
      <div className="flex items-center gap-2">
        <span className="font-medium text-foreground">{item.author_name || 'Someone'}</span>
        <span className="text-(--ui-text-tertiary)">
          {item.platform} {item.kind}
        </span>
        <span className="ml-auto tabular-nums text-(--ui-text-tertiary)">
          {new Date(item.created_time * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
        </span>
      </div>
      <p className="whitespace-pre-wrap text-(--ui-text-secondary)">{item.text}</p>
      {open ? (
        <>
          <Textarea onChange={e => setText(e.target.value)} rows={3} value={text} />
          <div className="flex gap-2">
            <Button disabled={!text.trim() || draft.isPending} onClick={() => draft.mutate()} size="xs">
              {M.inbox.saveDraft}
            </Button>
            <Button onClick={() => setOpen(false)} size="xs" variant="ghost">
              {M.calendar.cancel}
            </Button>
          </div>
        </>
      ) : (
        !item.pending_reply && (
          <div>
            <Button onClick={() => setOpen(true)} size="xs" variant="outline">
              {M.inbox.draft}
            </Button>
          </div>
        )
      )}
    </li>
  )
}

export function InboxPanel() {
  const { invalidate, key } = useMetaKeys()
  const items = useQuery({ queryFn: metaApi.inbox, queryKey: key('inbox') })
  const replies = useQuery({ queryFn: metaApi.replies, queryKey: key('replies') })

  const sync = useMutation({
    mutationFn: metaApi.syncInbox,
    onSuccess: () => void invalidate(),
    onError: error => notifyError(error, M.inbox.sync)
  })

  return (
    <section className="flex flex-col gap-3 p-4">
      <div className="flex items-center gap-3">
        <Button disabled={sync.isPending} onClick={() => sync.mutate()} size="sm" variant="outline">
          {M.inbox.sync}
        </Button>
        <span className="text-xs text-(--ui-text-tertiary)">{M.inbox.notice}</span>
      </div>

      {(replies.data?.length ?? 0) > 0 && (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-xs font-semibold text-foreground">{M.inbox.drafts}</h3>
          <ul className="flex flex-col gap-1.5">
            {replies.data!.map(reply => (
              <PendingReply key={reply.id} reply={reply} />
            ))}
          </ul>
        </div>
      )}

      {items.data && items.data.length === 0 && <p className="text-xs text-(--ui-text-tertiary)">{M.inbox.empty}</p>}
      <ul className="flex flex-col gap-1.5">
        {(items.data ?? []).map(item => (
          <ItemRow item={item} key={item.id} />
        ))}
      </ul>
    </section>
  )
}
