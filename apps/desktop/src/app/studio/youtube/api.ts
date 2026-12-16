/**
 * Data layer for the YouTube Studio page. Every call goes through the namespace-scoped plugin REST
 * door (`/api/plugins/youtube/*`, see `plugins/youtube/dashboard/plugin_api.py`), so it is profile- and
 * connection-aware like every other desktop REST call.
 *
 * The router never answers 401/403 (the desktop reads those as "reconnect the gateway"): a YouTube
 * sign-in problem is HTTP 424 with `detail.code === 'youtube_auth'`, which `describeError` surfaces.
 */

import { pluginRest } from '@/api/plugins'

import type {
  AnalyticsResult,
  CalendarEntry,
  CommentThread,
  LoginStart,
  LoginStatus,
  Playlist,
  PlaylistItem,
  ReplyDraft,
  UploadJob,
  UploadRequest,
  VideoPatch,
  VideosPage,
  YouTubeStatus,
  YouTubeVideo
} from './types'

const PLUGIN = 'youtube'

const enc = encodeURIComponent

function qs(params: Record<string, number | string | undefined>): string {
  const parts = Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== '')
    .map(([key, value]) => `${enc(key)}=${enc(String(value))}`)

  return parts.length ? `?${parts.join('&')}` : ''
}

const get = <T>(path: string) => pluginRest<T>(PLUGIN, path)
const send = <T>(method: string, path: string, body?: unknown) => pluginRest<T>(PLUGIN, path, { body, method })

/** Query-key root: every key is scoped per active profile/connection by the caller's hook. */
export const YOUTUBE_KEY = ['youtube'] as const

// ── connection ──────────────────────────────────────────────────────────────
export const getStatus = () => get<YouTubeStatus>('/status')
export const saveClient = (client_id: string, client_secret: string) =>
  send<YouTubeStatus>('POST', '/setup', { client_id, client_secret })
export const startLogin = () => send<LoginStart>('POST', '/auth/start')
export const getLoginStatus = (state: string) => get<LoginStatus>(`/auth/status${qs({ state })}`)
export const disconnect = () => send<YouTubeStatus>('POST', '/auth/disconnect')

// ── analytics ───────────────────────────────────────────────────────────────
export const getAnalytics = (p: {
  dimensions?: string
  end_date: string
  max_results?: number
  metrics?: string
  sort?: string
  start_date: string
}) => get<AnalyticsResult>(`/analytics${qs(p)}`)

// ── videos ──────────────────────────────────────────────────────────────────
export const getVideos = (pageToken = '') => get<VideosPage>(`/videos${qs({ page_token: pageToken })}`)
export const updateVideo = (id: string, patch: VideoPatch) => send<YouTubeVideo>('PATCH', `/videos/${enc(id)}`, patch)
export const startUpload = (body: UploadRequest) => send<UploadJob>('POST', '/uploads', body)
export const getUploads = () => get<{ uploads: UploadJob[] }>('/uploads')
export const resumeUpload = (id: number) => send<UploadJob>('POST', `/uploads/${id}/resume`)
export const setThumbnailFromPath = (videoId: string, path: string) =>
  send<unknown>('POST', `/videos/${enc(videoId)}/thumbnail-path`, { path })

export const uploadThumbnail = (videoId: string, file: { bytes: ArrayBuffer; contentType: string; name: string }) =>
  pluginRest<unknown>(PLUGIN, `/videos/${enc(videoId)}/thumbnail`, {
    method: 'POST',
    upload: { bytes: file.bytes, contentType: file.contentType, filename: file.name }
  })

// ── playlists ───────────────────────────────────────────────────────────────
export const getPlaylists = () => get<{ next_page_token: string; playlists: Playlist[] }>('/playlists')
export const createPlaylist = (title: string, description = '', privacy_status = 'private') =>
  send<Playlist>('POST', '/playlists', { description, privacy_status, title })
export const updatePlaylist = (
  id: string,
  patch: Partial<Pick<Playlist, 'description' | 'privacy_status' | 'title'>>
) => send<Playlist>('PATCH', `/playlists/${enc(id)}`, patch)
export const deletePlaylist = (id: string) => send<unknown>('DELETE', `/playlists/${enc(id)}`)
export const getPlaylistItems = (id: string) =>
  get<{ items: PlaylistItem[]; next_page_token: string }>(`/playlists/${enc(id)}/items`)
export const addPlaylistItem = (id: string, video_id: string) =>
  send<PlaylistItem>('POST', `/playlists/${enc(id)}/items`, { video_id })
export const removePlaylistItem = (itemId: string) => send<unknown>('DELETE', `/playlist-items/${enc(itemId)}`)

// ── comments + approval queue ───────────────────────────────────────────────
export const getComments = (videoId = '') =>
  get<{ next_page_token: string; threads: CommentThread[] }>(`/comments${qs({ video_id: videoId })}`)
export const getReplies = (status = '') => get<{ replies: ReplyDraft[] }>(`/replies${qs({ status })}`)

export const draftReply = (thread: Pick<CommentThread, 'author' | 'comment_id' | 'text' | 'video_id'>, text: string) =>
  send<ReplyDraft>('POST', '/replies', {
    author: thread.author,
    comment_id: thread.comment_id,
    original_text: thread.text,
    text,
    video_id: thread.video_id
  })

export const editReply = (id: number, text: string) => send<ReplyDraft>('PATCH', `/replies/${id}`, { text })
export const rejectReply = (id: number) => send<ReplyDraft>('POST', `/replies/${id}/reject`)

/** The human approval gate: posts the draft, and only if `text` is exactly what the reviewer is looking at. */
export const approveReply = (id: number, text: string) => send<ReplyDraft>('POST', `/replies/${id}/approve`, { text })

// ── content calendar ────────────────────────────────────────────────────────
export const getCalendar = () => get<{ entries: CalendarEntry[] }>('/calendar')
export const addCalendarEntry = (entry: Partial<CalendarEntry> & Pick<CalendarEntry, 'date' | 'title'>) =>
  send<CalendarEntry>('POST', '/calendar', entry)
export const updateCalendarEntry = (id: number, patch: Partial<CalendarEntry>) =>
  send<CalendarEntry>('PATCH', `/calendar/${id}`, patch)
export const deleteCalendarEntry = (id: number) => send<unknown>('DELETE', `/calendar/${id}`)
