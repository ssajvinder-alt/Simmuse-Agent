import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { Input } from '@/components/ui/input'

import {
  addPlaylistItem,
  createPlaylist,
  deletePlaylist,
  getPlaylistItems,
  getPlaylists,
  removePlaylistItem
} from './api'
import { fill, type YouTubeText } from './i18n'
import { attempt, ErrorLine, Pill, SectionTitle, useInvalidate, useYT } from './shared'
import type { Playlist } from './types'

function PlaylistItems({ playlist, text: y }: { playlist: Playlist; text: YouTubeText }) {
  const invalidate = useInvalidate()
  const [videoId, setVideoId] = useState('')
  const items = useYT(['playlist-items', playlist.id], () => getPlaylistItems(playlist.id))

  const refresh = () => Promise.all([invalidate('playlist-items', playlist.id), invalidate('playlists')])

  return (
    <div className="grid gap-2 pb-2 pl-3">
      {items.isPending && <PageLoader className="h-12" />}
      {items.isError && <ErrorLine error={items.error} onRetry={() => void items.refetch()} retryLabel={y.refresh} />}
      <ul>
        {items.data?.items.map(item => (
          <li className="flex items-center gap-2 py-0.5 text-xs" key={item.id}>
            <span className="min-w-0 flex-1 truncate">{item.title || item.video_id}</span>
            <Button
              onClick={async () => {
                await attempt(() => removePlaylistItem(item.id), y.playlists.remove)
                void refresh()
              }}
              size="xs"
              variant="ghost"
            >
              {y.playlists.remove}
            </Button>
          </li>
        ))}
      </ul>
      <form
        className="flex items-center gap-2"
        onSubmit={async e => {
          e.preventDefault()

          if (await attempt(() => addPlaylistItem(playlist.id, videoId.trim()), y.playlists.addVideo)) {
            setVideoId('')
            void refresh()
          }
        }}
      >
        <Input
          aria-label={y.playlists.videoId}
          onChange={e => setVideoId(e.target.value)}
          placeholder={y.playlists.videoId}
          value={videoId}
        />
        <Button disabled={!videoId.trim()} size="sm" type="submit" variant="secondary">
          {y.playlists.addVideo}
        </Button>
      </form>
    </div>
  )
}

export function Playlists({ text: y }: { text: YouTubeText }) {
  const invalidate = useInvalidate()
  const [name, setName] = useState('')
  const [open, setOpen] = useState<null | string>(null)
  const [toDelete, setToDelete] = useState<null | Playlist>(null)
  const lists = useYT(['playlists'], getPlaylists)

  return (
    <div className="grid gap-3">
      <SectionTitle>{y.tabs.playlists}</SectionTitle>
      <form
        className="flex items-center gap-2"
        onSubmit={async e => {
          e.preventDefault()

          if (await attempt(() => createPlaylist(name.trim()), y.playlists.create)) {
            setName('')
            void invalidate('playlists')
          }
        }}
      >
        <Input
          aria-label={y.playlists.name}
          onChange={e => setName(e.target.value)}
          placeholder={y.playlists.name}
          value={name}
        />
        <Button disabled={!name.trim()} size="sm" type="submit">
          {y.playlists.create}
        </Button>
      </form>

      {lists.isPending && <PageLoader className="h-24" />}
      {lists.isError && <ErrorLine error={lists.error} onRetry={() => void lists.refetch()} retryLabel={y.refresh} />}
      {lists.data && lists.data.playlists.length === 0 && <EmptyState title={y.playlists.empty} />}

      <ul>
        {lists.data?.playlists.map(p => (
          <li key={p.id}>
            <div className="flex items-center gap-2 rounded px-2 py-1.5 hover:bg-(--chrome-action-hover)">
              <button
                className="min-w-0 flex-1 truncate text-left text-xs font-medium"
                onClick={() => setOpen(open === p.id ? null : p.id)}
                type="button"
              >
                {p.title}
              </button>
              <Pill>{fill(y.playlists.count, p.item_count)}</Pill>
              <Pill>{p.privacy_status}</Pill>
              <Button onClick={() => setToDelete(p)} size="xs" variant="ghost">
                {y.delete}
              </Button>
            </div>
            {open === p.id && <PlaylistItems playlist={p} text={y} />}
          </li>
        ))}
      </ul>

      <ConfirmDialog
        confirmLabel={y.delete}
        description={y.playlists.deleteConfirm}
        destructive
        onClose={() => setToDelete(null)}
        onConfirm={async () => {
          if (toDelete) {
            await deletePlaylist(toDelete.id)
            void invalidate('playlists')
          }
        }}
        open={toDelete !== null}
        title={toDelete?.title ?? ''}
      />
    </div>
  )
}
