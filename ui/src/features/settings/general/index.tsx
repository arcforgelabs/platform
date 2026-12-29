import { useCallback, useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { sendJson, useMe } from '@/lib/api'
import { actionUrl } from '@/lib/me-account-api'
import { useTheme } from '@/context/theme-provider'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useSidebar } from '@/components/ui/sidebar'
import { Switch } from '@/components/ui/switch'
import { useOrganisation } from '@/components/layout/use-organisation'
import { AccountPage, Go, Part, Row } from '../components/account'
import { ContentSection } from '../components/content-section'
import { NotificationSettings } from './notifications'
import { OrgName } from './org-name'

const route = getRouteApi('/_authenticated/settings/general')

// The settings that are about the person, not about signing in, at the top
// of Settings (25 Nov 2026).
export function SettingsGeneral() {
  const { done } = route.useSearch()
  const navigate = route.useNavigate()
  const clearDone = useCallback(
    () => void navigate({ search: {}, replace: true }),
    [navigate]
  )
  return (
    <AccountPage
      title='General'
      description='Manage your organisation and console preferences.'
      done={done}
      clearDone={clearDone}
    >
      {() => (
        <div className='space-y-10'>
          <OrgName />
          <Preferences />
        </div>
      )}
    </AccountPage>
  )
}

export function AccountSettings() {
  return (
    <AccountPage
      title='Account'
      description='Your profile and sign-in details.'
    >
      {(a) => (
        <Part
          title='Your details'
          desc='Your name and the email you sign in with.'
        >
          <Row
            title={
              [a.profile.firstName, a.profile.lastName].join(' ').trim() ||
              'No name yet'
            }
            detail={a.profile.email}
          >
            {a.localStaging ? (
              <LocalName name={a.profile.firstName} />
            ) : (
              <Go href={actionUrl({ add: 'name' })}>Edit name</Go>
            )}
          </Row>
        </Part>
      )}
    </AccountPage>
  )
}
export function NotificationsSettings() {
  const { active: org } = useOrganisation()
  const { data: me } = useMe()
  return (
    <ContentSection
      title='Notifications'
      description='Security notices always stay on.'
    >
      {me?.uid && org ? (
        <NotificationSettings
          key={me.uid + '/' + org.id}
          account={org.id}
          recipient={me.uid}
          owner={org.role === 'owner'}
          name={org.name}
        />
      ) : (
        <p className='text-sm text-muted-foreground'>
          No notification settings available.
        </p>
      )}
    </ContentSection>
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

function LocalName({ name }: { name: string }) {
  const [error, failed] = useState(false)
  return (
    <form
      className='flex flex-wrap gap-2'
      onSubmit={async (e) => {
        e.preventDefault()
        try {
          await sendJson('PUT', '/api/me/account/name', {
            name: new FormData(e.currentTarget).get('name'),
          })
          window.location.reload()
        } catch {
          failed(true)
        }
      }}
    >
      <Input
        aria-label='Display name'
        name='name'
        defaultValue={name}
        required
        maxLength={80}
      />
      <Button size='sm'>Save name</Button>
      {error && <span role='alert'>Couldn’t save name.</span>}
    </form>
  )
}
