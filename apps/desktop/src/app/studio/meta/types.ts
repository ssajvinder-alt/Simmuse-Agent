export type MetaPlatform = 'facebook' | 'instagram'
export type PostKind = 'carousel' | 'post' | 'reel' | 'story'

export type PostStatus =
  | 'cancelled'
  | 'draft'
  | 'failed'
  | 'pending_approval'
  | 'published'
  | 'publishing'
  | 'scheduled'

export interface MetaAccount {
  ig_user_id: null | string
  ig_username: null | string
  page_id: string
  page_name: string
  published_last_24h?: number
}

export interface MetaStatus {
  accounts: MetaAccount[]
  app_configured: boolean
  connected: boolean
  cooldown_seconds: number
  limits: { max_publishes_per_day: number; max_replies_per_hour: number; post_approval: string }
  pending: { posts: number; replies: number }
  redirect_configured: boolean
}

export interface MetaPost {
  approved_by: null | string
  caption: string
  error: null | string
  id: number
  kind: PostKind
  link: string
  media_ids: number[]
  origin: 'agent' | 'human'
  page_id: string
  permalink: null | string
  platform: MetaPlatform
  scheduled_at: null | number
  status: PostStatus
}

export interface MetaMedia {
  alt: string
  filename: string
  id: number
  kind: 'image' | 'video'
  tags: string[]
  url: null | string
}

export interface InboxItem {
  author_name: string
  created_time: number
  id: number
  kind: 'comment' | 'dm'
  pending_reply: null | MetaReply
  platform: MetaPlatform
  status: 'ignored' | 'new' | 'replied'
  text: string
}

export interface MetaReply {
  author_name?: string
  id: number
  inbox_id: number
  kind?: 'comment' | 'dm'
  origin: 'agent' | 'human'
  original_text?: string
  status: 'approved' | 'failed' | 'pending_approval' | 'rejected' | 'sent'
  text: string
}

export interface InsightsResult {
  metrics: Record<string, null | number>
  unavailable: Record<string, string>
}

export interface NewPost {
  caption: string
  kind: PostKind
  media_ids: number[]
  platform: MetaPlatform
  scheduled_at?: string
}
