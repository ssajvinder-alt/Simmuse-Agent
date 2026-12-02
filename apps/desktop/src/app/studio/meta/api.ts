/**
 * Meta Studio REST client. The backend is the `meta_studio` plugin's own router
 * (`plugins/meta_studio/dashboard/plugin_api.py`); the renderer holds no tokens and
 * caches nothing durable, so every approval is a fresh server call.
 */

import { hermesApi } from '@/api/client'

import type {
  InboxItem,
  InsightsResult,
  MetaAccount,
  MetaMedia,
  MetaPost,
  MetaReply,
  MetaStatus,
  NewPost
} from './types'

const BASE = '/api/plugins/meta_studio'

type Method = 'DELETE' | 'GET' | 'POST'

function call<T>(path: string, method: Method = 'GET', body?: unknown): Promise<T> {
  return hermesApi<T>({ path: `${BASE}${path}`, method, ...(body === undefined ? {} : { body }) })
}

function query(params: Record<string, number | string | undefined>): string {
  const entries = Object.entries(params).filter(([, value]) => value !== undefined && value !== '')

  return entries.length ? `?${new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString()}` : ''
}

export const metaApi = {
  status: () => call<MetaStatus>('/status'),
  oauthUrl: () => call<{ state: string; url: string }>('/oauth/url'),
  oauthComplete: (redirectUrl: string) =>
    call<{ accounts: MetaAccount[] }>('/oauth/complete', 'POST', { redirect_url: redirectUrl }),
  disconnect: () => call<{ ok: boolean }>('/oauth/disconnect', 'POST'),
  refreshAccounts: () => call<{ accounts: MetaAccount[] }>('/accounts/refresh', 'POST'),

  posts: (since?: string, until?: string) =>
    call<{ posts: MetaPost[] }>(`/posts${query({ since, until })}`).then(r => r.posts),
  createPost: (post: NewPost) => call<{ post: MetaPost }>('/posts', 'POST', post).then(r => r.post),
  approvePost: (id: number) => call<{ post: MetaPost }>(`/posts/${id}/approve`, 'POST', {}).then(r => r.post),
  publishPost: (id: number) => call<{ post: MetaPost }>(`/posts/${id}/publish`, 'POST').then(r => r.post),
  cancelPost: (id: number) => call<{ post: MetaPost }>(`/posts/${id}/cancel`, 'POST').then(r => r.post),
  runDue: () => call<{ published: number[] }>('/posts/run-due', 'POST'),

  media: () => call<{ media: MetaMedia[] }>('/media').then(r => r.media),
  addMedia: (url: string, tags: string[]) => call<{ media: MetaMedia }>('/media', 'POST', { url, tags }),
  deleteMedia: (id: number) => call<{ ok: boolean }>(`/media/${id}`, 'DELETE'),

  inbox: () => call<{ items: InboxItem[] }>(`/inbox${query({ status: 'new' })}`).then(r => r.items),
  syncInbox: () => call<{ added: Record<string, number> }>('/inbox/sync', 'POST'),
  replies: () => call<{ replies: MetaReply[] }>('/replies').then(r => r.replies),
  draftReply: (inboxId: number, text: string) =>
    call<{ reply: MetaReply }>('/replies', 'POST', { inbox_id: inboxId, text }).then(r => r.reply),
  /** The only way a reply is sent: a person's explicit click on this exact text. */
  approveAndSend: (id: number, text: string) =>
    call<{ reply: MetaReply }>(`/replies/${id}/approve-and-send`, 'POST', { text }).then(r => r.reply),
  rejectReply: (id: number) => call<{ reply: MetaReply }>(`/replies/${id}/reject`, 'POST').then(r => r.reply),

  insights: (platform: 'facebook' | 'instagram', days: number) =>
    call<InsightsResult>(`/insights${query({ platform, days })}`)
}
