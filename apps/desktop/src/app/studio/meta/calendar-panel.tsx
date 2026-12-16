import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { notify, notifyError } from '@/store/notifications'

import { metaApi } from './api'
import { M } from './messages'
import { awaitingApproval, captionStats, groupByDay, localInputToIso, statusTone, type Tone } from './model'
import type { MetaMedia, MetaPlatform, MetaPost, PostKind } from './types'
import { useMetaKeys } from './use-meta'

const TONE_CLASS: Record<Tone, string> = {
  bad: 'bg-destructive/15 text-destructive',
  good: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
  neutral: 'bg-(--ui-bg-quaternary) text-(--ui-text-tertiary)',
  warn: 'bg-amber-500/15 text-amber-600 dark:text-amber-400'
}

const KINDS: readonly PostKind[] = ['post', 'reel', 'story', 'carousel']

const whenLabel = (post: MetaPost) =>
  post.scheduled_at
    ? new Date(post.scheduled_at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
    : ''

function PostRow({ post }: { post: MetaPost }) {
  const { invalidate } = useMetaKeys()
  const done = () => void invalidate()

  const approve = useMutation({
    mutationFn: () => metaApi.approvePost(post.id),
    onSuccess: done,
    onError: e => notifyError(e, M.calendar.approve)
  })
  const publish = useMutation({
    mutationFn: () => metaApi.publishPost(post.id),
    onSuccess: done,
    onError: e => {
      notifyError(e, M.calendar.publishNow)
      done()
    }
  })
  const cancel = useMutation({
    mutationFn: () => metaApi.cancelPost(post.id),
    onSuccess: done,
    onError: e => notifyError(e, M.calendar.cancel)
  })
  const closed = ['published', 'cancelled', 'publishing'].includes(post.status)

  return (
    <li className="flex flex-col gap-1.5 rounded-sm bg-(--ui-bg-quaternary) px-3 py-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium capitalize text-foreground">
          {post.platform} {post.kind}
        </span>
        <span className={cn('rounded-full px-1.5 py-px text-[0.625rem]', TONE_CLASS[statusTone(post.status)])}>
          {post.status.replace('_', ' ')}
        </span>
        {post.origin === 'agent' && <span className="text-(--ui-text-tertiary)">{M.calendar.agentMade}</span>}
        <span className="ml-auto tabular-nums text-(--ui-text-tertiary)">{whenLabel(post)}</span>
      </div>
      {post.caption && <p className="line-clamp-3 whitespace-pre-wrap text-(--ui-text-secondary)">{post.caption}</p>}
      {post.error && <p className="text-destructive">{post.error}</p>}
      {!closed && (
        <div className="flex gap-1.5">
          {(awaitingApproval(post) || post.status === 'draft') && (
            <Button disabled={approve.isPending} onClick={() => approve.mutate()} size="xs">
              {M.calendar.approve}
            </Button>
          )}
          {post.status === 'scheduled' && (
            <Button disabled={publish.isPending} onClick={() => publish.mutate()} size="xs" variant="outline">
              {M.calendar.publishNow}
            </Button>
          )}
          <Button disabled={cancel.isPending} onClick={() => cancel.mutate()} size="xs" variant="ghost">
            {M.calendar.cancel}
          </Button>
        </div>
      )}
    </li>
  )
}

function Composer({ media, onDone }: { media: MetaMedia[]; onDone: () => void }) {
  const { invalidate } = useMetaKeys()
  const [platform, setPlatform] = useState<MetaPlatform>('instagram')
  const [kind, setKind] = useState<PostKind>('post')
  const [caption, setCaption] = useState('')
  const [when, setWhen] = useState('')
  const [picked, setPicked] = useState<number[]>([])
  const stats = captionStats(caption, platform)

  const save = useMutation({
    mutationFn: () =>
      metaApi.createPost({ caption, kind, media_ids: picked, platform, scheduled_at: localInputToIso(when) }),
    onSuccess: () => {
      notify({ kind: 'success', message: 'Post saved' })
      void invalidate('posts')
      onDone()
    },
    onError: error => notifyError(error, M.calendar.save)
  })

  const toggle = (id: number) => setPicked(cur => (cur.includes(id) ? cur.filter(x => x !== id) : [...cur, id]))

  return (
    <form
      className="flex flex-col gap-2 rounded-sm bg-(--ui-bg-quaternary) p-3 text-xs"
      onSubmit={e => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <div className="flex flex-wrap gap-2">
        <label className="flex flex-col gap-1">
          {M.calendar.platform}
          <select
            className="rounded-sm bg-background px-2 py-1"
            onChange={e => setPlatform(e.target.value as MetaPlatform)}
            value={platform}
          >
            <option value="instagram">Instagram</option>
            <option value="facebook">Facebook</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {M.calendar.kind}
          <select
            className="rounded-sm bg-background px-2 py-1"
            onChange={e => setKind(e.target.value as PostKind)}
            value={kind}
          >
            {KINDS.map(k => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {M.calendar.when}
          <input
            className="rounded-sm bg-background px-2 py-1"
            onChange={e => setWhen(e.target.value)}
            type="datetime-local"
            value={when}
          />
        </label>
      </div>
      <label className="flex flex-col gap-1">
        {M.calendar.caption}
        <Textarea onChange={e => setCaption(e.target.value)} rows={4} value={caption} />
      </label>
      <p className={cn('tabular-nums', stats.overLimit ? 'text-destructive' : 'text-(--ui-text-tertiary)')}>
        {platform === 'instagram'
          ? `${stats.chars} / 2200 · ${M.calendar.hashtagsOf(stats.hashtags)}`
          : `${stats.chars}`}
        {stats.overLimit && ` · ${M.calendar.over}`}
      </p>
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1">{M.calendar.media}</legend>
        {media.length === 0 && <span className="text-(--ui-text-tertiary)">{M.calendar.noMedia}</span>}
        {media.map(item => (
          <label className="flex items-center gap-2" key={item.id}>
            <input checked={picked.includes(item.id)} onChange={() => toggle(item.id)} type="checkbox" />
            <span className="truncate">
              #{item.id} {item.kind} {item.filename}
            </span>
          </label>
        ))}
      </fieldset>
      <div className="flex gap-2">
        <Button disabled={save.isPending || stats.overLimit} size="sm" type="submit">
          {M.calendar.save}
        </Button>
        <Button onClick={onDone} size="sm" type="button" variant="ghost">
          {M.calendar.cancel}
        </Button>
      </div>
    </form>
  )
}

export function CalendarPanel() {
  const { key } = useMetaKeys()
  const [composing, setComposing] = useState(false)
  const posts = useQuery({ queryFn: () => metaApi.posts(), queryKey: key('posts'), refetchInterval: 30_000 })
  const media = useQuery({ queryFn: metaApi.media, queryKey: key('media') })
  const groups = groupByDay(posts.data ?? [])

  return (
    <section className="flex flex-col gap-3 p-4">
      <div>
        <Button onClick={() => setComposing(true)} size="sm">
          {M.calendar.new}
        </Button>
      </div>
      {composing && <Composer media={media.data ?? []} onDone={() => setComposing(false)} />}
      {posts.data && groups.length === 0 && <p className="text-xs text-(--ui-text-tertiary)">{M.calendar.empty}</p>}
      {groups.map(group => (
        <div className="flex flex-col gap-1.5" key={group.day}>
          <h3 className="text-xs font-semibold text-foreground">
            {group.day === 'unscheduled'
              ? M.calendar.unscheduled
              : new Date(`${group.day}T00:00`).toLocaleDateString([], { dateStyle: 'full' })}
          </h3>
          <ul className="flex flex-col gap-1.5">
            {group.posts.map(post => (
              <PostRow key={post.id} post={post} />
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
