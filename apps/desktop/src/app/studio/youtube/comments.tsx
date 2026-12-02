import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { Textarea } from '@/components/ui/textarea'
import { notify } from '@/store/notifications'

import { approveReply, draftReply, editReply, getComments, getReplies, rejectReply } from './api'
import { parseError } from './format'
import { fill, type YouTubeText } from './i18n'
import { attempt, ErrorLine, Pill, SectionTitle, useInvalidate, useYT } from './shared'
import type { CommentThread, ReplyDraft } from './types'

/**
 * One queued draft. The approval gate lives here: "Approve and post" sends the text EXACTLY as shown
 * in the box. If the box was edited, the edit is saved first so the reviewer approves what they read,
 * and the backend refuses (400) if the stored draft no longer matches what was sent.
 */
export function ReplyCard({
  draft,
  onChanged,
  text: y
}: {
  draft: ReplyDraft
  onChanged: () => void
  text: YouTubeText
}) {
  const [text, setText] = useState(draft.draft)
  const [busy, setBusy] = useState(false)

  const approve = async () => {
    setBusy(true)

    try {
      if (text.trim() !== draft.draft) {
        await editReply(draft.id, text)
      }

      await approveReply(draft.id, text)
      notify({ kind: 'success', message: y.comments.approved })
    } catch (error) {
      notify({ kind: 'error', message: parseError(error).message })
    } finally {
      setBusy(false)
      onChanged()
    }
  }

  const reject = async () => {
    await attempt(() => rejectReply(draft.id), y.comments.reject)
    onChanged()
  }

  return (
    <li className="grid gap-1.5 rounded bg-(--ui-bg-quaternary) p-2.5">
      {draft.original_text && (
        <blockquote className="border-l-2 border-(--ui-stroke-secondary) pl-2 text-[0.7rem] text-muted-foreground">
          <span className="font-medium">{fill(y.comments.replyingTo, draft.author || draft.comment_id)}</span>
          <div className="line-clamp-3 whitespace-pre-wrap">{draft.original_text}</div>
        </blockquote>
      )}
      <Textarea aria-label={y.comments.editDraft} onChange={e => setText(e.target.value)} rows={3} value={text} />
      {draft.status === 'failed' && <p className="text-[0.7rem] text-destructive">{draft.error}</p>}
      <div className="flex items-center gap-2">
        <Button disabled={busy || !text.trim()} onClick={() => void approve()} size="sm">
          {y.comments.approve}
        </Button>
        <Button disabled={busy} onClick={() => void reject()} size="sm" variant="ghost">
          {y.comments.reject}
        </Button>
        {draft.status === 'failed' && <Pill tone="warn">{y.comments.failed}</Pill>}
      </div>
    </li>
  )
}

function ThreadRow({
  onDrafted,
  text: y,
  thread
}: {
  onDrafted: () => void
  text: YouTubeText
  thread: CommentThread
}) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')

  return (
    <li className="grid gap-1 rounded px-2 py-2 hover:bg-(--chrome-action-hover)">
      <div className="flex items-baseline gap-2 text-xs">
        <span className="font-medium">{thread.author}</span>
        <span className="text-[0.65rem] text-(--ui-text-tertiary)">
          {new Date(thread.published_at).toLocaleDateString()}
        </span>
        {thread.reply_count > 0 && <Pill>{fill(y.comments.replies, thread.reply_count)}</Pill>}
      </div>
      <p className="whitespace-pre-wrap text-xs text-foreground/90">{thread.text}</p>
      {thread.can_reply && !open && (
        <Button className="justify-self-start" onClick={() => setOpen(true)} size="xs" variant="ghost">
          {y.comments.draftReply}
        </Button>
      )}
      {open && (
        <div className="grid gap-1.5">
          <Textarea
            onChange={e => setText(e.target.value)}
            placeholder={y.comments.draftPlaceholder}
            rows={2}
            value={text}
          />
          <div className="flex gap-2">
            <Button
              disabled={!text.trim()}
              onClick={async () => {
                if (await attempt(() => draftReply(thread, text.trim()), y.comments.draftReply)) {
                  setText('')
                  setOpen(false)
                  onDrafted()
                }
              }}
              size="sm"
              variant="secondary"
            >
              {y.comments.saveDraft}
            </Button>
            <Button onClick={() => setOpen(false)} size="sm" variant="ghost">
              {y.cancel}
            </Button>
          </div>
        </div>
      )}
    </li>
  )
}

export function Comments({ text: y }: { text: YouTubeText }) {
  const invalidate = useInvalidate()

  const queue = useYT(
    ['replies', 'pending'],
    async () => {
      const [pending, failed] = await Promise.all([getReplies('pending'), getReplies('failed')])

      return [...pending.replies, ...failed.replies]
    },
    { refetchInterval: 10_000 }
  )

  const threads = useYT(['comments'], () => getComments())

  return (
    <div className="grid gap-5">
      <section>
        <SectionTitle>{y.comments.queue}</SectionTitle>
        <p className="mb-2 text-[0.7rem] text-muted-foreground">{y.comments.approveHint}</p>
        {queue.isError && <ErrorLine error={queue.error} onRetry={() => void queue.refetch()} retryLabel={y.refresh} />}
        {queue.data?.length === 0 && <p className="py-2 text-xs text-muted-foreground">{y.comments.queueEmpty}</p>}
        <ul className="grid gap-2">
          {queue.data?.map(d => (
            // Keyed by id AND draft text so a draft revised elsewhere (the agent) re-seeds the box.
            <ReplyCard draft={d} key={`${d.id}:${d.draft}`} onChanged={() => void invalidate('replies')} text={y} />
          ))}
        </ul>
      </section>

      <section>
        <SectionTitle>{y.tabs.comments}</SectionTitle>
        {threads.isPending && <PageLoader className="h-24" />}
        {threads.isError && (
          <ErrorLine error={threads.error} onRetry={() => void threads.refetch()} retryLabel={y.refresh} />
        )}
        {threads.data && threads.data.threads.length === 0 && <EmptyState title={y.comments.empty} />}
        <ul>
          {threads.data?.threads.map(t => (
            <ThreadRow key={t.thread_id} onDrafted={() => void invalidate('replies')} text={y} thread={t} />
          ))}
        </ul>
      </section>
    </div>
  )
}
