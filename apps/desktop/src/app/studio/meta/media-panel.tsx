import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { notifyError } from '@/store/notifications'

import { metaApi } from './api'
import { M } from './messages'
import { useMetaKeys } from './use-meta'

export function MediaPanel() {
  const { invalidate, key } = useMetaKeys()
  const [url, setUrl] = useState('')
  const media = useQuery({ queryFn: metaApi.media, queryKey: key('media') })

  const add = useMutation({
    mutationFn: () => metaApi.addMedia(url.trim(), []),
    onSuccess: () => {
      setUrl('')
      void invalidate('media')
    },
    onError: error => notifyError(error, M.media.add)
  })

  const remove = useMutation({
    mutationFn: (id: number) => metaApi.deleteMedia(id),
    onSuccess: () => void invalidate('media'),
    onError: error => notifyError(error, M.media.delete)
  })

  return (
    <section className="flex flex-col gap-3 p-4">
      <form
        className="flex items-end gap-2"
        onSubmit={e => {
          e.preventDefault()
          add.mutate()
        }}
      >
        <label className="flex flex-1 flex-col gap-1 text-xs text-(--ui-text-secondary)">
          {M.media.url}
          <Input onChange={e => setUrl(e.target.value)} placeholder="https://cdn.example.com/photo.jpg" value={url} />
        </label>
        <Button disabled={!url.trim() || add.isPending} size="sm" type="submit">
          {M.media.add}
        </Button>
      </form>
      {media.data && media.data.length === 0 && <p className="text-xs text-(--ui-text-tertiary)">{M.media.empty}</p>}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-2">
        {(media.data ?? []).map(item => (
          <li className="flex flex-col gap-1 rounded-sm bg-(--ui-bg-quaternary) p-2 text-xs" key={item.id}>
            {item.kind === 'image' && item.url ? (
              <img
                alt={item.alt || item.filename}
                className="aspect-square w-full rounded-sm object-cover"
                loading="lazy"
                src={item.url}
              />
            ) : (
              <div className="grid aspect-square w-full place-items-center rounded-sm bg-(--ui-bg-tertiary) text-(--ui-text-tertiary)">
                {item.kind}
              </div>
            )}
            <span className="truncate text-(--ui-text-secondary)">
              #{item.id} {item.filename}
            </span>
            <Button onClick={() => remove.mutate(item.id)} size="xs" variant="ghost">
              {M.media.delete}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}
