import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { registerPluginLocales } from '@/i18n/plugin-i18n'
import { $notifications } from '@/store/notifications'

import { ReplyCard } from './comments'
import { YOUTUBE_LOCALES, YOUTUBE_PLUGIN_ID, type YouTubeText } from './i18n'
import type { ReplyDraft } from './types'

// The page's i18n hook is exercised in the plugin test; here the card gets plain strings.
const y = {
  cancel: 'Cancel',
  comments: {
    approve: 'Approve and post',
    approved: 'Reply posted.',
    editDraft: 'Edit draft',
    failed: 'Failed',
    reject: 'Reject',
    replyingTo: 'Replying to {0}'
  }
} as unknown as YouTubeText

const draft = (over: Partial<ReplyDraft> = {}): ReplyDraft => ({
  author: 'Ann',
  comment_id: 'c1',
  draft: 'Thanks!',
  error: '',
  id: 7,
  original_text: 'Great video',
  posted_id: '',
  status: 'pending',
  video_id: 'v1',
  ...over
})

describe('reply approval card', () => {
  let api: ReturnType<typeof vi.fn>
  let dispose: () => void

  beforeEach(() => {
    dispose = registerPluginLocales(YOUTUBE_PLUGIN_ID, YOUTUBE_LOCALES)
    api = vi.fn().mockResolvedValue({})
    Object.defineProperty(window, 'hermesDesktop', { configurable: true, value: { api } })
  })

  afterEach(() => {
    cleanup()
    dispose()
    Reflect.deleteProperty(window, 'hermesDesktop')
  })

  const calls = () => api.mock.calls.map(([req]) => `${req.method} ${req.path}`)

  it('posts nothing until Approve is pressed, then approves the draft exactly as shown', async () => {
    const onChanged = vi.fn()

    render(<ReplyCard draft={draft()} onChanged={onChanged} text={y} />)
    expect(api).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Approve and post' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())

    expect(calls()).toEqual(['POST /api/plugins/youtube/replies/7/approve'])
    expect(api.mock.calls[0][0].body).toEqual({ text: 'Thanks!' })
  })

  it('saves an edited draft first, then approves the edited text', async () => {
    const onChanged = vi.fn()

    render(<ReplyCard draft={draft()} onChanged={onChanged} text={y} />)
    fireEvent.change(screen.getByLabelText('Edit draft'), { target: { value: 'Thanks a lot!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Approve and post' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())

    expect(calls()).toEqual(['PATCH /api/plugins/youtube/replies/7', 'POST /api/plugins/youtube/replies/7/approve'])
    expect(api.mock.calls[1][0].body).toEqual({ text: 'Thanks a lot!' })
  })

  it('a refused approval (draft changed under the reviewer) surfaces the message and still refreshes', async () => {
    api.mockRejectedValueOnce(
      new Error('400: {"detail":{"code":"bad_request","message":"The draft changed since you reviewed it."}}')
    )

    const onChanged = vi.fn()

    render(<ReplyCard draft={draft()} onChanged={onChanged} text={y} />)
    fireEvent.click(screen.getByRole('button', { name: 'Approve and post' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())

    expect(JSON.stringify($notifications.get())).toContain('The draft changed since you reviewed it.')
  })

  it('Reject calls the reject route and never the approve route', async () => {
    const onChanged = vi.fn()

    render(<ReplyCard draft={draft()} onChanged={onChanged} text={y} />)
    fireEvent.click(screen.getByRole('button', { name: 'Reject' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())

    expect(calls()).toEqual(['POST /api/plugins/youtube/replies/7/reject'])
  })
})
