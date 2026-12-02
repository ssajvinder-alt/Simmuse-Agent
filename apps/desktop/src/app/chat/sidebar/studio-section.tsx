import { useStore } from '@nanostores/react'
import { memo } from 'react'

import { Codicon } from '@/components/ui/codicon'
import { DisclosureCaret } from '@/components/ui/disclosure-caret'
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem
} from '@/components/ui/sidebar'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'
import { $sidebarStudioOpen, setSidebarStudioOpen } from '@/store/studio'

import type { AppView } from '../../routes'
import { STUDIO_PAGES } from '../../studio/pages'
import type { SidebarNavItem } from '../../types'

import { navRowClass } from './nav-group'

interface SidebarStudioSectionProps {
  currentView: AppView
  onNavigate: (item: SidebarNavItem) => void
  pathname: string
}

/** The sidebar's Studio section: one row per `STUDIO_PAGES` entry. Rendered
 *  from the table, so a feature agent never edits the sidebar. */
export const SidebarStudioSection = memo(function SidebarStudioSection({
  currentView,
  onNavigate,
  pathname
}: SidebarStudioSectionProps) {
  const { t } = useI18n()
  const open = useStore($sidebarStudioOpen)

  return (
    <SidebarGroup className="shrink-0 p-0 pb-2" data-tour="sidebar-studio">
      <button
        aria-expanded={open}
        className="group/studio mb-0.5 flex h-6 w-full items-center gap-1 rounded-lg px-2 text-left text-[0.6875rem] font-semibold tracking-[0.06em] text-(--ui-text-tertiary) uppercase transition-colors [-webkit-app-region:no-drag] hover:text-foreground"
        onClick={() => setSidebarStudioOpen(!open)}
        type="button"
      >
        <span>{t.studio.section}</span>
        <DisclosureCaret
          className="opacity-0 transition-opacity group-hover/studio:opacity-100 group-focus-visible/studio:opacity-100"
          open={open}
        />
      </button>
      {open && (
        <SidebarGroupContent>
          <SidebarMenu className="gap-px">
            {STUDIO_PAGES.map(page => {
              const label = t.studio.pages[page.id].title
              const active = currentView === 'extension' && pathname === page.path

              return (
                <SidebarMenuItem key={page.id}>
                  <SidebarMenuButton
                    aria-current={active ? 'page' : undefined}
                    className={navRowClass(active)}
                    data-tip-region=""
                    onClick={() =>
                      onNavigate({
                        id: `studio.${page.id}`,
                        label,
                        icon: props => <Codicon name={page.codicon} {...props} />,
                        route: page.path
                      })
                    }
                    tooltip={t.studio.pages[page.id].tagline}
                    type="button"
                  >
                    <Codicon
                      className={cn(
                        'size-4 shrink-0 text-[color-mix(in_srgb,currentColor_72%,transparent)]',
                        active && 'text-primary'
                      )}
                      name={page.codicon}
                      size="1rem"
                    />
                    <span className="min-w-0 truncate">{label}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              )
            })}
          </SidebarMenu>
        </SidebarGroupContent>
      )}
    </SidebarGroup>
  )
})
