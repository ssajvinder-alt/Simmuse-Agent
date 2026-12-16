/**
 * Meta Studio copy. English only for now: this page ships behind the Studio entry and its strings
 * are kept in one module so locale files can adopt them later without touching the components.
 */

export const M = {
  title: 'Meta Studio',
  subtitle: 'Instagram and Facebook Pages',
  tabs: { calendar: 'Calendar', inbox: 'Inbox', media: 'Media', insights: 'Insights', account: 'Account' },
  approvalBanner: (posts: number, replies: number) =>
    `${posts} post${posts === 1 ? '' : 's'} and ${replies} repl${replies === 1 ? 'y' : 'ies'} waiting for your approval`,
  cooldown: (wait: string) => `Meta asked us to slow down. Publishing and syncing resume in about ${wait}.`,
  connect: {
    title: 'Connect Meta',
    intro:
      'Saju Rai uses the official Meta Graph API with your own Meta app. Nothing is posted or sent without the steps below.',
    stepApp: 'Add META_APP_ID and META_APP_SECRET to your .env file (secrets never go in config.yaml).',
    stepRedirect: 'Set meta_studio.oauth_redirect_uri in config.yaml to the redirect URL registered in your Meta app.',
    stepConnect:
      'Open Facebook Login, approve the Pages and Instagram permissions, then paste the address you land on.',
    open: 'Open Facebook Login',
    paste: 'Paste the full address you were redirected to',
    finish: 'Finish connecting',
    connected: 'Connected accounts',
    refresh: 'Refresh accounts',
    disconnect: 'Disconnect',
    noInstagram: 'No Instagram professional account linked to this Page',
    docs: 'The setup guide lists every Meta App Review step you must complete before real accounts work.'
  },
  calendar: {
    new: 'New post',
    empty: 'Nothing planned yet. Create a post, or ask the agent to plan a content calendar.',
    unscheduled: 'Unscheduled',
    approve: 'Approve',
    publishNow: 'Publish now',
    cancel: 'Cancel',
    agentMade: 'Drafted by the agent',
    account: 'Account',
    platform: 'Platform',
    kind: 'Format',
    caption: 'Caption',
    media: 'Media',
    when: 'Schedule for',
    save: 'Save post',
    noMedia: 'Add media in the Media tab first.',
    over: 'Over the Instagram limit',
    hashtagsOf: (n: number) => `${n} / 30 hashtags`
  },
  media: {
    url: 'Public https URL of an image or video',
    add: 'Add to library',
    empty: 'No media yet. Instagram fetches media itself, so add a public https link.',
    delete: 'Remove'
  },
  inbox: {
    sync: 'Check for new comments and messages',
    empty: 'No new comments or messages.',
    drafts: 'Replies waiting for approval',
    approveSend: 'Approve and send',
    reject: 'Discard',
    draft: 'Write a reply',
    saveDraft: 'Save as draft',
    notice: 'Nothing is sent until you approve the exact text.',
    sentToast: 'Reply sent'
  },
  insights: {
    days: 'Last',
    load: 'Load insights',
    unavailable: 'Unavailable on this Graph version',
    empty: 'Pick an account type to load its numbers.'
  }
} as const
