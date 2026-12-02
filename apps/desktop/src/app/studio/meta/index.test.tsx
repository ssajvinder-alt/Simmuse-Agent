import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { InboxItem, MetaPost, MetaReply, MetaStatus } from './types'

const mocks = vi.hoisted(() => ({
  api: {
    status: vi.fn(),
    posts: vi.fn(),
    media: vi.fn(),
    inbox: vi.fn(),
    replies: vi.fn(),
    approvePost: vi.fn(),
    approveAndSend: vi.fn(),
    rejectReply: vi.fn(),
    runDue: vi.fn(),
    oauthUrl: vi.fn(),
    oauthComplete: vi.fn()
  },
  notify: vi.fn(),
  notifyError: vi.fn()
}))

vi.mock('./api', () => ({ metaApi: mocks.api }))
vi.mock('@/store/notifications', () => ({ notify: mocks.notify, notifyError: mocks.notifyError }))

vi.mock('@/store/profile', async () => {
  const { atom } = await import('nanostores')

  return { $activeGatewayProfile: atom('default') }
})

import { MetaStudioPage } from './index'

const base: MetaStatus = {
  accounts: [{ ig_user_id: 'IG1', ig_username: 'acme', page_id: 'P1', page_name: 'Acme' }],
  app_configured: true,
  connected: true,
  cooldown_seconds: 0,
  limits: { max_publishes_per_day: 25, max_replies_per_hour: 20, post_approval: 'required' },
  pending: { posts: 0, replies: 0 },
  redirect_configured: true
}

const agentPost: MetaPost = {
  approved_by: null,
  caption: 'Spring sale starts Friday',
  error: null,
  id: 7,
  kind: 'post',
  link: '',
  media_ids: [],
  origin: 'agent',
  page_id: 'P1',
  permalink: null,
  platform: 'instagram',
  scheduled_at: Math.floor(Date.now() / 1000) + 3600,
  status: 'pending_approval'
}

const item: InboxItem = {
  author_name: 'Ana',
  created_time: 1,
  id: 3,
  kind: 'comment',
  pending_reply: null,
  platform: 'instagram',
  status: 'new',
  text: 'Do you ship abroad?'
}

const draft: MetaReply = {
  author_name: 'Ana',
  id: 21,
  inbox_id: 3,
  kind: 'comment',
  origin: 'agent',
  original_text: 'Do you ship abroad?',
  status: 'pending_approval',
  text: 'Yes, we ship worldwide.'
}

function setup(status: Partial<MetaStatus> = {}) {
  mocks.api.status.mockResolvedValue({ ...base, ...status })
  mocks.api.posts.mockResolvedValue([agentPost])
  mocks.api.media.mockResolvedValue([])
  mocks.api.inbox.mockResolvedValue([item])
  mocks.api.replies.mockResolvedValue([draft])
  mocks.api.runDue.mockResolvedValue({ published: [] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MetaStudioPage />
    </QueryClientProvider>
  )
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => cleanup())

describe('MetaStudioPage', () => {
  it('walks a person through setup instead of showing tabs when not connected', async () => {
    setup({ app_configured: false, connected: false, redirect_configured: false })

    expect(await screen.findByText(/META_APP_ID and META_APP_SECRET/)).toBeTruthy()
    expect(screen.queryByText('Calendar')).toBeNull()
    expect(mocks.api.posts).not.toHaveBeenCalled()
  })

  it('shows Meta rate-limit cooldown and the approval banner', async () => {
    setup({ cooldown_seconds: 600, pending: { posts: 1, replies: 2 } })

    expect(await screen.findByText(/slow down. Publishing and syncing resume in about 10 min/)).toBeTruthy()
    expect(screen.getByText('1 post and 2 replies waiting for your approval')).toBeTruthy()
  })

  it('lets a person approve an agent-drafted post, and nothing is approved before the click', async () => {
    mocks.api.approvePost.mockResolvedValue({ ...agentPost, status: 'scheduled' })
    setup()

    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }))

    await waitFor(() => expect(mocks.api.approvePost).toHaveBeenCalledWith(7))
    expect(mocks.api.approvePost).toHaveBeenCalledTimes(1)
  })

  it('sends a reply only after the explicit click, using the text as edited', async () => {
    mocks.api.approveAndSend.mockResolvedValue({ ...draft, status: 'sent' })
    setup()

    fireEvent.click(await screen.findByText('Inbox'))
    const box = await screen.findByDisplayValue('Yes, we ship worldwide.')

    expect(mocks.api.approveAndSend).not.toHaveBeenCalled()

    fireEvent.change(box, { target: { value: 'Yes, we ship worldwide. Delivery takes 5 days.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Approve and send' }))

    await waitFor(() =>
      expect(mocks.api.approveAndSend).toHaveBeenCalledWith(21, 'Yes, we ship worldwide. Delivery takes 5 days.')
    )
  })

  it('discarding a draft never calls send', async () => {
    mocks.api.rejectReply.mockResolvedValue({ ...draft, status: 'rejected' })
    setup()

    fireEvent.click(await screen.findByText('Inbox'))
    fireEvent.click(await screen.findByRole('button', { name: 'Discard' }))

    await waitFor(() => expect(mocks.api.rejectReply).toHaveBeenCalledWith(21))
    expect(mocks.api.approveAndSend).not.toHaveBeenCalled()
  })
})
