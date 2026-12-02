// The Studio sidebar section and its placeholder pages; `Translations.studio`.
export interface StudioPageTranslations {
  title: string
  tagline: string
}

export interface StudioTranslations {
  section: string
  comingSoon: string
  emptyTitle: (title: string) => string
  emptyBody: string
  backToChat: string
  pages: {
    youtube: StudioPageTranslations
    meta: StudioPageTranslations
    whatsapp: StudioPageTranslations
    voiceAgents: StudioPageTranslations
  }
}
