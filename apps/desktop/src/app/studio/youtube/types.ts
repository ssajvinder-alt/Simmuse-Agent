/** Shapes returned by the `youtube` plugin's REST router (`plugins/youtube/dashboard/plugin_api.py`). */

export interface YouTubeChannel {
  id: string
  title: string
  description: string
  custom_url: string
  published_at: string
  thumbnail: string
  uploads_playlist: string
  stats: { subscribers: number; views: number; videos: number; subscribers_hidden: boolean }
}

export interface YouTubeStatus {
  configured: boolean
  connected: boolean
  client_id: string
  channel: YouTubeChannel | null
  error: string
}

export interface LoginStart {
  auth_url: string
  state: string
  redirect_uri: string
}

export interface LoginStatus {
  status: 'done' | 'error' | 'pending' | 'unknown'
  error: string
}

export interface YouTubeVideo {
  id: string
  title: string
  description: string
  tags: string[]
  category_id: string
  published_at: string
  thumbnail: string
  privacy_status: string
  publish_at: string
  upload_status: string
  duration: string
  stats: { commentCount?: number; likeCount?: number; viewCount?: number }
}

export interface VideosPage {
  videos: YouTubeVideo[]
  next_page_token: string
  total: number
}

export interface VideoPatch {
  title?: string
  description?: string
  tags?: string[]
  category_id?: string
  privacy_status?: string
  /** RFC 3339 to schedule; `''` clears a schedule. */
  publish_at?: string
}

export interface UploadJob {
  id: number
  path: string
  title: string
  status: 'done' | 'failed' | 'queued' | 'uploading'
  bytes_sent: number
  total: number
  video_id: string
  error: string
}

export interface UploadRequest {
  path: string
  title: string
  description?: string
  tags?: string[]
  privacy_status?: string
  publish_at?: string
}

export interface AnalyticsResult {
  columns: string[]
  rows: unknown[][]
  records: Array<Record<string, number | string>>
}

export interface Playlist {
  id: string
  title: string
  description: string
  privacy_status: string
  item_count: number
}

export interface PlaylistItem {
  id: string
  video_id: string
  title: string
  position: number
}

export interface CommentReply {
  id: string
  author: string
  text: string
}

export interface CommentThread {
  thread_id: string
  comment_id: string
  video_id: string
  author: string
  text: string
  likes: number
  published_at: string
  reply_count: number
  can_reply: boolean
  replies: CommentReply[]
}

export type ReplyStatus = 'failed' | 'pending' | 'posted' | 'rejected'

export interface ReplyDraft {
  id: number
  comment_id: string
  video_id: string
  author: string
  original_text: string
  draft: string
  status: ReplyStatus
  error: string
  posted_id: string
}

export type CalendarStatus = 'idea' | 'published' | 'scheduled' | 'scripted' | 'skipped'

export interface CalendarEntry {
  id: number
  date: string
  title: string
  description: string
  tags: string[]
  status: CalendarStatus
  video_id: string
  notes: string
}

/** A plugin error body: `detail` is `{code, message, ...}` (see the router's `_call`). */
export interface YouTubeErrorDetail {
  code: 'bad_request' | 'youtube_api' | 'youtube_auth'
  message: string
  reauth?: boolean
  reason?: string
}
