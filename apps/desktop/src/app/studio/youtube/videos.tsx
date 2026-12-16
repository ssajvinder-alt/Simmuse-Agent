import { useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { Field, FieldHint } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { notify } from '@/store/notifications'

import { getUploads, getVideos, resumeUpload, setThumbnailFromPath, startUpload, updateVideo, YOUTUBE_KEY } from './api'
import { formatCount, formatDuration, localToRfc3339, parseTags, rfc3339ToLocal } from './format'
import { fill, type YouTubeText } from './i18n'
import { attempt, ErrorLine, Pill, SectionTitle, useInvalidate, useScope, useYT } from './shared'
import type { UploadJob, VideosPage, YouTubeVideo } from './types'

const PRIVACY = ['private', 'unlisted', 'public'] as const

function PrivacySelect({
  onChange,
  text: y,
  value
}: {
  onChange: (v: string) => void
  text: YouTubeText
  value: string
}) {
  return (
    <Select onValueChange={onChange} value={value}>
      <SelectTrigger>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {PRIVACY.map(p => (
          <SelectItem key={p} value={p}>
            {y.videos.privacyOptions[p]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

async function pickPath(extensions: string[], title: string): Promise<string> {
  const [path] = await window.hermesDesktop.selectPaths({ filters: [{ extensions, name: title }], title })

  return path ?? ''
}

function UploadDialog({ onClose, text: y }: { onClose: () => void; text: YouTubeText }) {
  const invalidate = useInvalidate()
  const [path, setPath] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [tags, setTags] = useState('')
  const [privacy, setPrivacy] = useState<string>('private')
  const [when, setWhen] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setBusy(true)

    const job = await attempt(
      () =>
        startUpload({
          description,
          path,
          privacy_status: privacy,
          publish_at: localToRfc3339(when),
          tags: parseTags(tags),
          title
        }),
      y.videos.upload
    )

    setBusy(false)

    if (job) {
      void invalidate('uploads')
      onClose()
    }
  }

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{y.videos.upload}</DialogTitle>
          <DialogDescription>{y.videos.uploadHint}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <div className="flex items-center gap-2 text-xs">
            <Button
              onClick={async () => {
                const picked = await pickPath(['mp4', 'mov', 'mkv', 'webm', 'avi', 'm4v'], y.videos.upload)

                if (picked) {
                  setPath(picked)
                  setTitle(t => t || (picked.split(/[\\/]/).pop() ?? '').replace(/\.[^.]+$/, ''))
                }
              }}
              size="sm"
              variant="secondary"
            >
              {y.videos.chooseFile}
            </Button>
            <span className="min-w-0 flex-1 truncate text-muted-foreground">{path || y.videos.noFile}</span>
          </div>
          <Field htmlFor="yt-up-title" label={y.videos.titleLabel}>
            <Input id="yt-up-title" maxLength={100} onChange={e => setTitle(e.target.value)} value={title} />
          </Field>
          <Field htmlFor="yt-up-desc" label={y.videos.descriptionLabel} optional optionalLabel="">
            <Textarea id="yt-up-desc" onChange={e => setDescription(e.target.value)} rows={4} value={description} />
          </Field>
          <Field htmlFor="yt-up-tags" label={y.videos.tagsLabel}>
            <Input id="yt-up-tags" onChange={e => setTags(e.target.value)} value={tags} />
          </Field>
          <div className="grid items-start gap-3 sm:grid-cols-2">
            <Field label={y.videos.privacy}>
              <PrivacySelect onChange={setPrivacy} text={y} value={privacy} />
            </Field>
            <Field htmlFor="yt-up-when" label={y.videos.schedule}>
              <Input id="yt-up-when" onChange={e => setWhen(e.target.value)} type="datetime-local" value={when} />
              <FieldHint>{y.videos.scheduleHint}</FieldHint>
            </Field>
          </div>
        </div>
        <DialogFooter>
          <Button onClick={onClose} variant="ghost">
            {y.cancel}
          </Button>
          <Button disabled={busy || !path || !title.trim()} onClick={() => void submit()}>
            {y.videos.start}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function EditDialog({ onClose, text: y, video }: { onClose: () => void; text: YouTubeText; video: YouTubeVideo }) {
  const invalidate = useInvalidate()
  const [title, setTitle] = useState(video.title)
  const [description, setDescription] = useState(video.description)
  const [tags, setTags] = useState(video.tags.join(', '))
  const [privacy, setPrivacy] = useState(video.privacy_status || 'private')
  const [when, setWhen] = useState(rfc3339ToLocal(video.publish_at))
  const [busy, setBusy] = useState(false)

  const save = async () => {
    setBusy(true)

    // Only send what changed: videos.update is a read-modify-write on the backend, and a
    // schedule forces `private`, so privacy is sent only when no schedule is set.
    const publishAt = localToRfc3339(when)
    const patch: Parameters<typeof updateVideo>[1] = {}

    if (title !== video.title) {
      patch.title = title
    }

    if (description !== video.description) {
      patch.description = description
    }

    if (tags !== video.tags.join(', ')) {
      patch.tags = parseTags(tags)
    }

    if (publishAt !== video.publish_at) {
      patch.publish_at = publishAt
    }

    if (!publishAt && privacy !== video.privacy_status) {
      patch.privacy_status = privacy
    }

    const updated = Object.keys(patch).length ? await attempt(() => updateVideo(video.id, patch), y.videos.edit) : video

    setBusy(false)

    if (updated) {
      notify({ kind: 'success', message: y.videos.saved })
      void invalidate('videos')
      onClose()
    }
  }

  const pickThumbnail = async () => {
    const path = await pickPath(['jpg', 'jpeg', 'png', 'gif'], y.videos.thumbnail)

    if (path && (await attempt(() => setThumbnailFromPath(video.id, path), y.videos.thumbnail))) {
      notify({ kind: 'success', message: y.videos.thumbnailDone })
      void invalidate('videos')
    }
  }

  return (
    <Dialog onOpenChange={open => !open && onClose()} open>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{y.videos.edit}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3">
          <Field htmlFor="yt-ed-title" label={y.videos.titleLabel}>
            <Input id="yt-ed-title" maxLength={100} onChange={e => setTitle(e.target.value)} value={title} />
          </Field>
          <Field htmlFor="yt-ed-desc" label={y.videos.descriptionLabel}>
            <Textarea id="yt-ed-desc" onChange={e => setDescription(e.target.value)} rows={6} value={description} />
          </Field>
          <Field htmlFor="yt-ed-tags" label={y.videos.tagsLabel}>
            <Input id="yt-ed-tags" onChange={e => setTags(e.target.value)} value={tags} />
          </Field>
          <div className="grid items-start gap-3 sm:grid-cols-2">
            <Field label={y.videos.privacy}>
              <PrivacySelect onChange={setPrivacy} text={y} value={privacy} />
            </Field>
            <Field htmlFor="yt-ed-when" label={y.videos.schedule}>
              <Input id="yt-ed-when" onChange={e => setWhen(e.target.value)} type="datetime-local" value={when} />
              <FieldHint>{y.videos.scheduleHint}</FieldHint>
            </Field>
          </div>
        </div>
        <DialogFooter>
          <Button className="mr-auto" onClick={() => void pickThumbnail()} variant="secondary">
            {y.videos.thumbnail}
          </Button>
          <Button onClick={onClose} variant="ghost">
            {y.cancel}
          </Button>
          <Button disabled={busy || !title.trim()} onClick={() => void save()}>
            {y.save}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function UploadRow({ job, text: y }: { job: UploadJob; text: YouTubeText }) {
  const invalidate = useInvalidate()
  const pct = job.total ? Math.min(100, Math.round((job.bytes_sent / job.total) * 100)) : 0

  return (
    <li className="flex items-center gap-2 py-1 text-xs">
      <span className="min-w-0 flex-1 truncate">{job.title}</span>
      {job.status === 'uploading' && <span className="tabular-nums text-muted-foreground">{pct}%</span>}
      <Pill tone={job.status === 'done' ? 'ok' : job.status === 'failed' ? 'warn' : 'muted'}>
        {y.videos.status[job.status]}
      </Pill>
      {job.status === 'failed' && (
        <Button
          onClick={async () => {
            await attempt(() => resumeUpload(job.id), y.videos.resume)
            void invalidate('uploads')
          }}
          size="xs"
          title={job.error}
          variant="outline"
        >
          {y.videos.resume}
        </Button>
      )}
    </li>
  )
}

export function Videos({ text: y }: { text: YouTubeText }) {
  const [uploadOpen, setUploadOpen] = useState(false)
  const [editing, setEditing] = useState<null | YouTubeVideo>(null)
  const scope = useScope()

  const page = useInfiniteQuery({
    getNextPageParam: (last: VideosPage) => last.next_page_token || undefined,
    initialPageParam: '',
    queryFn: ({ pageParam }) => getVideos(String(pageParam)),
    queryKey: [...YOUTUBE_KEY, ...scope, 'videos']
  })

  const uploads = useYT(['uploads'], getUploads, { refetchInterval: 3000 })
  const list = page.data?.pages.flatMap((p: VideosPage) => p.videos) ?? []
  const jobs = uploads.data?.uploads ?? []
  const active = [...jobs.filter(j => j.status !== 'done'), ...jobs.filter(j => j.status === 'done').slice(0, 2)]

  return (
    <div className="grid gap-4">
      <SectionTitle
        actions={
          <Button onClick={() => setUploadOpen(true)} size="sm">
            {y.videos.upload}
          </Button>
        }
      >
        {y.tabs.videos}
      </SectionTitle>

      {active.length > 0 && (
        <section>
          <h3 className="text-[0.65rem] font-medium uppercase text-(--ui-text-tertiary)">{y.videos.uploads}</h3>
          <ul>
            {active.map(job => (
              <UploadRow job={job} key={job.id} text={y} />
            ))}
          </ul>
        </section>
      )}

      {page.isPending && list.length === 0 && <PageLoader className="h-32" />}
      {page.isError && <ErrorLine error={page.error} onRetry={() => void page.refetch()} retryLabel={y.refresh} />}
      {page.data && list.length === 0 && <EmptyState title={y.videos.empty} />}

      <ul className="grid gap-px">
        {list.map(video => (
          <li className="flex items-center gap-3 rounded px-2 py-1.5 hover:bg-(--chrome-action-hover)" key={video.id}>
            {video.thumbnail ? (
              <img alt="" className="h-9 w-16 shrink-0 rounded-sm object-cover" src={video.thumbnail} />
            ) : (
              <div className="h-9 w-16 shrink-0 rounded-sm bg-(--ui-bg-quaternary)" />
            )}
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium">{video.title}</div>
              <div className="flex items-center gap-2 text-[0.65rem] text-(--ui-text-tertiary)">
                <span>{formatCount(video.stats.viewCount ?? 0)} views</span>
                <span>{formatDuration(video.duration)}</span>
                <Pill tone={video.privacy_status === 'public' ? 'ok' : 'muted'}>
                  {y.videos.privacyOptions[video.privacy_status as (typeof PRIVACY)[number]] ?? video.privacy_status}
                </Pill>
                {video.publish_at && (
                  <span>{fill(y.videos.scheduledFor, new Date(video.publish_at).toLocaleString())}</span>
                )}
              </div>
            </div>
            <Button onClick={() => setEditing(video)} size="xs" variant="outline">
              {y.videos.edit}
            </Button>
          </li>
        ))}
      </ul>

      {page.hasNextPage && (
        <Button
          className="justify-self-start"
          disabled={page.isFetchingNextPage}
          onClick={() => void page.fetchNextPage()}
          size="sm"
          variant="secondary"
        >
          {y.videos.loadMore}
        </Button>
      )}

      {uploadOpen && <UploadDialog onClose={() => setUploadOpen(false)} text={y} />}
      {editing && <EditDialog onClose={() => setEditing(null)} text={y} video={editing} />}
    </div>
  )
}
