/**
 * Plugin-scoped copy for the YouTube Studio page, registered under the plugin id by
 * `plugins/youtube-studio/plugin.tsx` (never touching core `en.ts`). English is the fallback for
 * every other locale; add a language by adding a bundle next to `en` in `YOUTUBE_LOCALES`.
 */

import { useMemo } from 'react'

import { type PluginLocaleBundles, type PluginTranslate, usePluginI18n } from '@/i18n/plugin-i18n'

export const YOUTUBE_PLUGIN_ID = 'youtube-studio'

const en = {
  nav: 'YouTube',
  title: 'YouTube Studio',
  openStudio: 'Open YouTube Studio',
  refresh: 'Refresh',
  save: 'Save',
  cancel: 'Cancel',
  delete: 'Delete',
  loading: 'Loading…',
  loadFailed: 'Could not load this section.',
  tabs: { overview: 'Overview', videos: 'Videos', playlists: 'Playlists', comments: 'Comments', calendar: 'Calendar' },
  connect: {
    title: 'Connect your channel',
    intro:
      'Create an OAuth client of type "Desktop app" in Google Cloud (YouTube Data API v3 and YouTube Analytics API enabled), then paste its credentials here. The secret is stored in your .env, never shown again.',
    clientId: 'OAuth client id',
    clientSecret: 'OAuth client secret',
    saveClient: 'Save credentials',
    signIn: 'Sign in with Google',
    waiting: 'Waiting for you to finish in the browser…',
    connected: 'Connected',
    disconnect: 'Disconnect',
    disconnectConfirm: 'Disconnect this channel? Tokens are revoked and removed from this machine.',
    signedIn: 'Signed in.',
    failed: 'Sign-in did not complete',
    reauth: 'Google rejected the saved sign-in. Sign in again.',
    enablePlugin:
      'The agent tools need the plugin enabled: run "hermes plugins enable youtube" and start a new session.'
  },
  overview: {
    subscribers: 'Subscribers',
    views: 'Total views',
    videos: 'Videos',
    range: 'Last {0} days',
    watchMinutes: 'Watch minutes',
    gained: 'Subscribers gained',
    lost: 'Subscribers lost',
    likes: 'Likes',
    comments: 'Comments',
    viewsInRange: 'Views',
    noAnalytics: 'No analytics for this range yet. Analytics lags about two days.',
    topVideos: 'Top videos',
    hidden: 'hidden'
  },
  videos: {
    empty: 'No uploads yet.',
    upload: 'Upload video',
    uploadHint:
      'Resumable upload from a file on the machine running Saju Rai. New uploads are private unless you pick otherwise.',
    chooseFile: 'Choose file…',
    noFile: 'No file chosen',
    titleLabel: 'Title',
    descriptionLabel: 'Description',
    tagsLabel: 'Tags (comma separated)',
    privacy: 'Visibility',
    schedule: 'Publish at (local time)',
    scheduleHint: 'Scheduling keeps the video private until then.',
    start: 'Start upload',
    uploads: 'Uploads',
    resume: 'Resume',
    edit: 'Edit',
    thumbnail: 'Set thumbnail…',
    thumbnailDone: 'Thumbnail updated.',
    saved: 'Video updated.',
    loadMore: 'Load more',
    scheduledFor: 'Scheduled {0}',
    status: { done: 'Done', failed: 'Failed', queued: 'Queued', uploading: 'Uploading' },
    privacyOptions: { public: 'Public', unlisted: 'Unlisted', private: 'Private' }
  },
  playlists: {
    empty: 'No playlists yet.',
    create: 'New playlist',
    name: 'Name',
    items: 'Videos',
    addVideo: 'Add video',
    videoId: 'Video id',
    remove: 'Remove',
    deleteConfirm: 'Delete this playlist? The videos stay on your channel.',
    count: '{0} videos'
  },
  comments: {
    empty: 'No comments.',
    queue: 'Approval queue',
    queueEmpty: 'Nothing waiting for approval.',
    draftReply: 'Draft reply',
    draftPlaceholder: 'Write a reply…',
    saveDraft: 'Queue for approval',
    approve: 'Approve and post',
    reject: 'Reject',
    editDraft: 'Edit draft',
    postedAs: 'Posted',
    rejected: 'Rejected',
    failed: 'Failed',
    approveHint: 'Nothing is posted to YouTube until you approve it here. Agent drafts land in this queue too.',
    replyingTo: 'Replying to {0}',
    approved: 'Reply posted.',
    stale: 'The draft changed since you opened it. Review it and approve again.',
    replies: '{0} replies'
  },
  calendar: {
    empty: 'Nothing planned. Ask the agent for a content calendar or add an entry.',
    add: 'Add entry',
    date: 'Date',
    titleLabel: 'Working title',
    notes: 'Notes',
    status: { idea: 'Idea', scripted: 'Scripted', scheduled: 'Scheduled', published: 'Published', skipped: 'Skipped' }
  }
}

export type YouTubeMessages = typeof en

export const YOUTUBE_LOCALES: PluginLocaleBundles = { en }

type Bound<T> = {
  [K in keyof T]: T[K] extends object ? Bound<T[K]> : string
}

function bind<T extends object>(t: PluginTranslate, template: T, prefix = ''): Bound<T> {
  const out = {} as Record<string, unknown>

  for (const [key, value] of Object.entries(template)) {
    const path = prefix ? `${prefix}.${key}` : key

    out[key] = value && typeof value === 'object' ? bind(t, value as object, path) : t(path)
  }

  return out as Bound<T>
}

export type YouTubeText = Bound<YouTubeMessages>

/** Substitute `{0}`, `{1}`… in a resolved message. */
export const fill = (template: string, ...args: Array<number | string>): string =>
  template.replace(/\{(\d+)\}/g, (_, i) => String(args[Number(i)] ?? ''))

export function useYouTubeText(): YouTubeText {
  const t = usePluginI18n(YOUTUBE_PLUGIN_ID)

  return useMemo(() => bind(t, en), [t])
}
