import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { addPlaylistItem, approveReply, getAnalytics, getVideos, setThumbnailFromPath, updateVideo } from './api'

describe('YouTube plugin REST calls', () => {
  let api: ReturnType<typeof vi.fn>

  beforeEach(() => {
    api = vi.fn().mockResolvedValue({})
    Object.defineProperty(window, 'hermesDesktop', { configurable: true, value: { api } })
  })

  afterEach(() => {
    Reflect.deleteProperty(window, 'hermesDesktop')
  })

  it('stays inside the youtube plugin namespace and encodes ids and query values', async () => {
    await getVideos('a b&c')
    await addPlaylistItem('PL/1', 'v 1')
    await getAnalytics({ end_date: '2026-12-01', metrics: 'views,likes', start_date: '2026-11-01' })

    expect(api.mock.calls.map(([req]) => `${req.method ?? 'GET'} ${req.path}`)).toEqual([
      'GET /api/plugins/youtube/videos?page_token=a%20b%26c',
      'POST /api/plugins/youtube/playlists/PL%2F1/items',
      'GET /api/plugins/youtube/analytics?end_date=2026-12-01&metrics=views%2Clikes&start_date=2026-11-01'
    ])
  })

  it('sends only the fields given when patching a video', async () => {
    await updateVideo('v1', { publish_at: '2027-01-01T10:00:00Z' })

    expect(api).toHaveBeenCalledWith(
      expect.objectContaining({
        body: { publish_at: '2027-01-01T10:00:00Z' },
        method: 'PATCH',
        path: '/api/plugins/youtube/videos/v1'
      })
    )
  })

  it('approval posts the exact reviewed text to the approve route', async () => {
    await approveReply(7, 'Thanks for watching!')

    expect(api).toHaveBeenCalledWith(
      expect.objectContaining({
        body: { text: 'Thanks for watching!' },
        method: 'POST',
        path: '/api/plugins/youtube/replies/7/approve'
      })
    )
  })

  it('thumbnails go by path to the local-file route', async () => {
    await setThumbnailFromPath('v1', '/tmp/t.png')

    expect(api).toHaveBeenCalledWith(
      expect.objectContaining({ body: { path: '/tmp/t.png' }, path: '/api/plugins/youtube/videos/v1/thumbnail-path' })
    )
  })
})
