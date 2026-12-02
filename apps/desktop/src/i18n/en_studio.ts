import type { Translations } from './types'

// Studio sidebar section + placeholder pages, composed by en.ts. Brand names
// stay as written in every locale; only the framing copy is translatable.
export const enStudio = {
  studio: {
    section: 'Studio',
    comingSoon: 'Coming soon',
    emptyTitle: title => `${title} is on its way`,
    emptyBody: 'This workspace is being built. When it lands it will appear right here, ready to use.',
    backToChat: 'Back to chat',
    pages: {
      youtube: { title: 'YouTube', tagline: 'Plan, script and publish video' },
      meta: { title: 'Meta', tagline: 'Instagram and Facebook, in one place' },
      whatsapp: { title: 'WhatsApp', tagline: 'Conversations and broadcasts' },
      voiceAgents: { title: 'Voice Agents', tagline: 'Agents that talk and listen' }
    }
  }
} satisfies Pick<Translations, 'studio'>
