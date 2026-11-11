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
      desc='Password, two-step sign-in and passkeys.'
    >
      {accountsUrl ? (
        <Button asChild>
          <a href={signingInUrl(accountsUrl)}>
            <ExternalLink />
            Manage sign-in
          </a>
        </Button>
      ) : (
        <p className='text-sm text-muted-foreground'>
          Sign-in settings are not connected yet.
        </p>
      )}
    </ContentSection>
  )
}
