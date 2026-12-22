import { Outlet } from '@tanstack/react-router'
import { getCookie } from '@/lib/cookies'
import { useScope } from '@/lib/organisation-context'
import { cn } from '@/lib/utils'
import { LayoutProvider } from '@/context/layout-provider'
import { SearchProvider } from '@/context/search-provider'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { AppSidebar } from '@/components/layout/app-sidebar'
import {
  SectionSidebar,
  SectionPanelProvider,
} from '@/components/layout/section-sidebar'
import { SkipToMain } from '@/components/skip-to-main'
import { SupportChat } from '@/components/support-chat'
import { PilotShell } from '@/features/gateways/pilot'
import { AccountGate } from '@/features/onboarding'

type AuthenticatedLayoutProps = {
  children?: React.ReactNode
}

export function AuthenticatedLayout({ children }: AuthenticatedLayoutProps) {
  const scope = useScope()
  return (
    <SearchProvider>
      <LayoutProvider>
        {/* Desktop: the main sidebar starts as the icon rail, as the
            Blacksmith console (Samuel, 24 Nov 2026). The Arc Forge mark
            opens it (Samuel, 25 Nov 2026) and the choice is kept. The phone
            drawer opens on its own state. */}
        <SidebarProvider defaultOpen={getCookie('sidebar_state') === 'true'}>
          <PilotShell>
            <SectionPanelProvider>
              <SkipToMain />
              <AppSidebar />
              <SectionSidebar />
              <SidebarInset
                className={cn(
                  // Set content container, so we can use container queries
                  '@container/content',

                  // If layout is fixed, set the height
                  // to 100svh to prevent overflow
                  'has-data-[layout=fixed]:h-svh',

                  // If layout is fixed and sidebar is inset,
                  // set the height to 100svh - spacing (total margins) to prevent overflow
                  'peer-data-[variant=inset]:has-data-[layout=fixed]:h-[calc(100svh-(var(--spacing)*4))]',

                  // Desktop: the rounded panel keeps its shape at the window
                  // height, and long pages scroll inside it (Samuel, 24 Nov
                  // 2026). The scroll bar sits inside the panel.
                  'md:peer-data-[variant=inset]:h-[calc(100svh-(var(--spacing)*4))] md:peer-data-[variant=inset]:overflow-y-auto'
                )}
              >
                <AccountGate key={scope.id ?? 'unassigned'}>
                  {children ?? <Outlet />}
                </AccountGate>
                <SupportChat />
              </SidebarInset>
            </SectionPanelProvider>
          </PilotShell>
        </SidebarProvider>
      </LayoutProvider>
    </SearchProvider>
  )
}
