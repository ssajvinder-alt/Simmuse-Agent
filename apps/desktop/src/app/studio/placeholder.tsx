import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Codicon } from '@/components/ui/codicon'
import { useI18n } from '@/i18n'

import type { StudioPage } from './pages'

/** The shared empty state for a Studio page whose feature has not landed yet.
 *  Motion is transform/opacity only and collapses under reduced motion via the
 *  global rule in styles.css. */
export function StudioPlaceholder({ onBack, page }: { onBack: () => void; page: StudioPage }) {
  const { t } = useI18n()
  const copy = t.studio.pages[page.id]

  return (
    <section
      aria-labelledby={`studio-${page.id}-title`}
      className="relative grid h-full min-h-0 place-items-center overflow-hidden px-6 py-12"
    >
      <div aria-hidden className="aura-accent pointer-events-none absolute inset-0" />
      <div className="motion-rise relative flex max-w-md flex-col items-center text-center">
        <div className="studio-glyph mb-6 grid size-16 place-items-center rounded-2xl text-primary">
          <Codicon name={page.codicon} size="1.75rem" />
        </div>
        <Badge className="mb-3" variant="outline">
          {t.studio.comingSoon}
        </Badge>
        <h1
          className="text-balance text-2xl font-semibold tracking-tight text-foreground"
          id={`studio-${page.id}-title`}
        >
          {t.studio.emptyTitle(copy.title)}
        </h1>
        <p className="mt-1 text-sm font-medium text-(--ui-text-secondary)">{copy.tagline}</p>
        <p className="mt-3 text-pretty text-sm leading-relaxed text-(--ui-text-tertiary)">{t.studio.emptyBody}</p>
        <Button className="mt-6" onClick={onBack} variant="secondary">
          {t.studio.backToChat}
        </Button>
      </div>
    </section>
  )
}
