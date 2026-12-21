import { useCallback } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import { actionUrl } from '@/lib/me-account-api'
import { useTheme } from '@/context/theme-provider'
import { useSidebar } from '@/components/ui/sidebar'
import { Switch } from '@/components/ui/switch'
import { AccountPage, Go, Part, Row } from '../components/account'
import { NotificationSettings } from './notifications'
import { OrgName } from './org-name'

const route = getRouteApi('/_authenticated/settings/general')

// The settings that are about the person, not about signing in, at the top
// of Settings (Samuel, 25 Nov 2026).
export function SettingsGeneral() {
  const { data: me } = useMe()
  const { done } = route.useSearch()
  const navigate = route.useNavigate()
  const clearDone = useCallback(
    () => void navigate({ search: {}, replace: true }),
    [navigate]
  )
  return (
    <AccountPage
      title='General'
      description='Manage your organisation, account and console preferences.'
      done={done}
      clearDone={clearDone}
    >
      {(a) => {
        const name = `${a.profile.firstName} ${a.profile.lastName}`.trim()
        return (
          <div className='space-y-10'>
            <OrgName />
            <Part
              title='Your details'
              desc='Your name and the email you sign in with.'
            >
              <Row title={name || 'No name yet'} detail={a.profile.email}>
                <Go href={actionUrl({ add: 'name' })}>Edit name</Go>
              </Row>
            </Part>
            <Preferences />
            {me?.uid &&
              me.accounts?.map((org) => (
                <NotificationSettings
                  key={me.uid + '/' + org.id}
                  account={org.id}
                  recipient={me.uid!}
                  owner={org.role === 'owner'}
                  name={org.name}
                />
              ))}
          </div>
        )
      }}
    </AccountPage>
  )
}
function Preferences() {
  const { mode, setMode } = useTheme()
  const { open, setOpen, isMobile } = useSidebar()
  return (
    <Part title='Preferences'>
      <Row title='Theme' detail='Choose how the console looks in this browser.'>
        <select
          aria-label='Theme'
          className='rounded-lg border bg-background px-3 py-1.5'
          value={mode}
          onChange={(event) => {
            const next = event.currentTarget.value
            if (next === 'system' || next === 'dark' || next === 'light')
              setMode(next)
          }}
        >
          <option value='system'>System</option>
          <option value='light'>Light</option>
          <option value='dark'>Dark</option>
        </select>
      </Row>
      {!isMobile && (
        <Row
          title='Expanded sidebar'
          detail='Show labels beside the navigation icons.'
        >
          <Switch
            aria-label='Expanded sidebar'
            checked={open}
            onCheckedChange={setOpen}
          />
        </Row>
      )}
    </Part>
  )
}
