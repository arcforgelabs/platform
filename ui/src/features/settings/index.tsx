import { Outlet } from '@tanstack/react-router'
import { Separator } from '@/components/ui/separator'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'

export function Settings() {
  return (
    <>
      {/* ===== Top Heading ===== */}
      <Header title='Settings' />

      <Main>
        <div className='space-y-0.5'>
          <h1 className='text-2xl font-semibold tracking-tight max-md:sr-only md:text-3xl'>
            Settings
          </h1>
          <p className='text-muted-foreground max-md:text-sm'>
            Sign-in and appearance.
          </p>
        </div>
        <Separator className='my-4 lg:my-6' />
        <div className='flex flex-col gap-2 lg:flex-row lg:gap-12'>
          {/* One section needs no section menu. */}
          {/* The section's pages are in the second sidebar (desktop) and
              the tabs at the top (phone). */}
          <div className='flex w-full p-1'>
            <Outlet />
          </div>
        </div>
      </Main>
    </>
  )
}
