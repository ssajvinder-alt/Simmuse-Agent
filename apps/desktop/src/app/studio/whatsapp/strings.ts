// UI copy for WhatsApp Studio. English only for now: the screens are opt-in and self-contained, so
// the copy lives here instead of widening every core locale bundle (see the unfinished-items note
// in website/docs/user-guide/features/whatsapp-marketing.md).

export const S = {
  title: 'WhatsApp Marketing',
  subtitle: 'Consent-first campaigns over the official WhatsApp Business Cloud API.',
  tabs: { campaigns: 'Campaigns', contacts: 'Contacts', inbox: 'Inbox', overview: 'Overview', templates: 'Templates' },
  loading: 'Loading WhatsApp Marketing',
  loadFailed: 'Could not reach the WhatsApp Marketing service',
  loadFailedHint:
    'Enable the whatsapp-marketing plugin (plugins.enabled in config.yaml) and make sure the backend is running.',
  retry: 'Retry',
  notConfiguredTitle: 'Connect your WhatsApp Business account',
  notConfiguredBody:
    'Add WHATSAPP_CLOUD_PHONE_NUMBER_ID, WHATSAPP_CLOUD_ACCESS_TOKEN and WHATSAPP_CLOUD_WABA_ID to your .env. You can prepare contacts and drafts now; nothing sends until they are set.',
  consent: { none: 'No consent', opted_in: 'Opted in', opted_out: 'Opted out' },
  overview: {
    contacts: 'Contacts',
    optedIn: 'Opted in',
    noConsent: 'No consent',
    optedOut: 'Opted out',
    sent: 'Sent',
    delivered: 'Delivered',
    read: 'Read',
    replied: 'Replied',
    failed: 'Failed',
    unread: 'Unread replies',
    active: 'Active campaigns',
    limits: (cap: number, perSecond: number, hours: number) =>
      `Pacing: ${perSecond} messages/second, ${cap} per rolling 24 hours, at most one marketing message per contact every ${hours}h.`,
    rules:
      'Only contacts with a recorded opt-in are ever messaged. Replies to people who wrote to you are free-form only inside the 24-hour window.'
  },
  contacts: {
    search: 'Search name or phone',
    all: 'All consent states',
    import: 'Import CSV',
    addOptIn: 'Record opt-in',
    empty: 'No contacts yet',
    emptyHint: 'Import a CSV or record an opt-in. Contacts without consent are stored but never messaged.',
    optOut: 'Opt out',
    optOutTitle: 'Opt this contact out?',
    optOutBody: 'They will never receive marketing messages until they send START themselves.',
    since: (date: string, source: string) => `${date} via ${source}`,
    importTitle: 'Import contacts from CSV',
    importHint:
      'Needs a phone column. Optional: name, tags, opt_in, consent_source, consent_date, and any custom columns.',
    pickFile: 'Choose a CSV file',
    orPaste: 'or paste CSV text',
    consentSource: 'Where did these contacts agree?',
    consentSourcePlaceholder: 'e.g. Website signup form, Jan 2026',
    attest:
      'I confirm that every row marked opt_in agreed to receive WhatsApp marketing messages from us through this source.',
    attestNeedsSource: 'Name the consent source to attest.',
    noPhone: 'No phone column found in the first row.',
    noConsentNote:
      'Rows without a consent attestation are imported as contacts with no consent and will not be messaged.',
    listName: 'Add to list (optional)',
    run: 'Import',
    result: (r: {
      created: number
      updated: number
      opted_in: number
      no_consent: number
      blocked_opted_out: number
    }) =>
      `${r.created} new, ${r.updated} updated, ${r.opted_in} opted in, ${r.no_consent} without consent, ${r.blocked_opted_out} skipped (already opted out).`,
    invalidRows: (n: number) => `${n} row(s) had an invalid phone number and were skipped.`,
    optInTitle: 'Record an opt-in',
    optInHint: 'Record how and when this person agreed. This is your evidence if consent is ever questioned.',
    phone: 'Phone (with country code)',
    name: 'Name',
    source: 'Consent source',
    evidence: 'Evidence (form id, link, note)',
    save: 'Record opt-in',
    cancel: 'Cancel'
  },
  templates: {
    sync: 'Sync from Meta',
    create: 'New template',
    empty: 'No templates yet',
    emptyHint: 'Create a template and submit it to Meta. Only approved templates can be sent.',
    submit: 'Submit to Meta',
    rejected: (reason: string) => `Rejected: ${reason || 'no reason given'}`,
    createTitle: 'New message template',
    name: 'Name (lowercase, digits, underscores)',
    language: 'Language code',
    category: 'Category',
    header: 'Header (optional)',
    body: 'Body, variables as {{1}} {{2}}',
    footer: 'Footer (optional)',
    marketingNote: 'Marketing templates automatically get a one-tap "Stop promotions" button.',
    submitNow: 'Submit to Meta for review now',
    save: 'Save template'
  },
  campaigns: {
    create: 'New campaign',
    empty: 'No campaigns yet',
    emptyHint: 'Pick an approved template and an audience, preview who will receive it, then schedule.',
    createTitle: 'New campaign',
    name: 'Campaign name',
    template: 'Approved template',
    noTemplates: 'No approved templates yet. Submit one and sync its status first.',
    audience: 'Audience',
    allOptedIn: 'All opted-in contacts',
    list: 'List',
    tagsAny: 'Only contacts with any of these tags',
    excludeTags: 'Exclude tags',
    attrKey: 'Attribute',
    attrValue: 'equals',
    params: 'Template variables, one per line ({name|there}, {phone}, {city})',
    preview: 'Preview audience',
    eligible: (n: number) => `${n} opted-in contact(s) will receive this`,
    excluded: { frequency_cap: 'messaged too recently', no_consent: 'no consent', opted_out: 'opted out' },
    blockers: {
      'missing-params': 'Some contacts are missing a variable value; give it a fallback like {name|there}.',
      'no-eligible-contacts': 'No opted-in contacts match this audience.',
      'template-not-approved': 'The template is not approved by Meta yet.'
    },
    overCap: (cap: number) => `More contacts than the ${cap}/24h cap: the campaign will continue on following days.`,
    saveDraft: 'Create draft',
    start: 'Start now',
    schedule: 'Schedule',
    scheduleAt: 'Send at',
    pause: 'Pause',
    resume: 'Resume',
    cancel: 'Cancel campaign',
    confirmStart: 'Start this campaign?',
    confirmStartBody: (name: string) =>
      `"${name}" will message only opted-in contacts, re-checked one by one at send time. Opt-outs received meanwhile are honoured.`,
    stats: {
      total: 'Audience',
      sent: 'Sent',
      delivered: 'Delivered',
      read: 'Read',
      replied: 'Replied',
      failed: 'Failed',
      skipped: 'Skipped',
      optOuts: 'Opt-outs'
    },
    keepOpen:
      'Sending continues while this window is open. Schedule `hermes whatsapp-marketing tick` in cron to send in the background.'
  },
  inbox: {
    empty: 'No replies yet',
    emptyHint: 'Messages sent to your business number appear here.',
    pick: 'Select a conversation',
    placeholder: 'Write a reply',
    send: 'Send',
    windowOpen: (left: string) => `Reply window open for ${left}`,
    windowClosed:
      'The 24-hour window has closed. WhatsApp only allows an approved template to restart this conversation.',
    unknownSender: 'Not a marketing contact'
  }
} as const
