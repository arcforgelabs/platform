import { Outlet } from '@tanstack/react-router'
import { Palette, ShieldCheck } from 'lucide-react'
import { Separator } from '@/components/ui/separator'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { SidebarNav } from './components/sidebar-nav'

const sidebarNavItems = [
  {
    title: 'Sign-in and security',
    href: '/settings/security',
    icon: <ShieldCheck size={18} />,
  },
  {
    title: 'Appearance',
    href: '/settings/appearance',
    icon: <Palette size={18} />,
  },
]

export function Settings() {
  return (
    <>
      {/* ===== Top Heading ===== */}
      <Header title='Settings' />

      <Main>
        <div className='space-y-0.5'>
          <h1 className='text-2xl font-bold tracking-tight max-md:sr-only md:text-3xl'>
            Settings
          </h1>
          <p className='text-muted-foreground max-md:text-sm'>
            Sign-in and appearance.
          </p>
        </div>
        <Separator className='my-4 lg:my-6' />
        <div className='flex flex-col gap-2 lg:flex-row lg:gap-12'>
          {/* One section needs no section menu. */}
          {sidebarNavItems.length > 1 && (
            <aside className='top-0 lg:sticky lg:w-1/5'>
              <SidebarNav items={sidebarNavItems} />
            </aside>
          )}
          <div className='flex w-full p-1'>
            <Outlet />
          </div>
        </div>
      </Main>
    </>
  )
}
