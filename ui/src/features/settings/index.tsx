import { Outlet } from '@tanstack/react-router'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'

// Settings: the second sidebar (desktop) or the tabs (phone) already say
// Settings, so each page starts with its own name (Samuel, 24 Nov 2026:
// option A, no subtitle), in one centred column.
export function Settings() {
  return (
    <>
      <Header title='Settings' />
      <Main>
        <div className='mx-auto flex w-full max-w-2xl md:pt-6'>
          <Outlet />
        </div>
      </Main>
    </>
  )
}
