import { ExternalLink } from 'lucide-react'
import { useMe } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { ContentSection } from '../components/content-section'

// Password, two-step sign-in, passkeys and recovery codes are kept by the
// sign-in service (Keycloak). The console sends the person to Keycloak's
// own Signing in page; each step there uses the Arc Forge sign-in pages.
function signingInUrl(accountsUrl: string) {
  return `${accountsUrl.replace(/\/+$/, '')}/account-security/signing-in`
}

export function SettingsSecurity() {
  const { data: me } = useMe()
  const accountsUrl = me?.accountsUrl

  return (
    <ContentSection
      title='Sign-in and security'
      desc='Change your password, two-step sign-in, passkeys and recovery codes.'
    >
      <div className='space-y-6'>
        {accountsUrl ? (
          <Button asChild>
            <a href={signingInUrl(accountsUrl)}>
              <ExternalLink />
              Manage sign-in
            </a>
          </Button>
        ) : (
          <p className='text-sm text-muted-foreground'>
            Sign-in settings are not connected yet. It comes in a later release.
          </p>
        )}

        <details className='text-sm'>
          <summary className='cursor-pointer font-medium'>
            Can't sign in?
          </summary>
          <ul className='mt-2 list-disc space-y-1 ps-5 text-muted-foreground'>
            <li>
              Forgot your password: on the sign-in page, choose{' '}
              <em>Forgot password?</em>. You still need your code app, passkey
              or a recovery code.
            </li>
            <li>
              Lost your phone: choose <em>Try another way</em>, then{' '}
              <em>Recovery code</em>. Then make a new sheet of codes here.
            </li>
            <li>
              No codes left: ask your organisation admin. They check who you
              are, then you set up two-step sign-in again.
            </li>
          </ul>
        </details>
      </div>
    </ContentSection>
  )
}
