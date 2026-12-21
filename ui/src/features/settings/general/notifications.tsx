import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, getJson, sendJson } from '@/lib/api'
import { Switch } from '@/components/ui/switch'
import { FutureAction } from '@/components/future-action'
import { Part, Row } from '../components/account'
import { useAccountFeatures } from '../components/account-features'

const labels = {
  'agent.ready': 'Agent ready',
  'backup.failed': 'Backup failed',
  'support.reply': 'Support reply',
  billing: 'Billing',
  incident: 'Service incident',
}
type Preference = {
  recipientId: string
  accountId: string
  category: keyof typeof labels
  channel: 'email' | 'inbox'
  enabled: boolean
  preferenceRevision: string
}

export function NotificationSettings({
  account,
  recipient,
  owner,
  name,
}: {
  account: string
  owner?: boolean
  recipient: string
  name: string
}) {
  const enabled = useAccountFeatures(account)?.preferences === true
  const client = useQueryClient()
  const path = '/api/accounts/' + account + '/preferences'
  const queryKey = ['notice-preferences', path, recipient]
  const q = useQuery({
    queryKey,
    enabled,
    queryFn: () => getJson<{ preferences: Preference[] }>(path),
    retry: false,
    gcTime: 0,
  })
  const save = useMutation({
    mutationFn: ({
      category,
      channel,
      enabled,
      preferenceRevision,
    }: Preference) =>
      sendJson('PUT', path, { category, channel, enabled, preferenceRevision }),
    onSettled: () => client.invalidateQueries({ queryKey }),
  })
  if (!enabled)
    return (
      <Part
        title={'Notifications · ' + name}
        desc='Security notices always stay on.'
      >
        {Object.entries(labels)
          .filter(([key]) => key !== 'billing' || owner)
          .map(([key, label]) => (
            <Row key={key} title={label}>
              <div className='flex flex-wrap gap-2'>
                {['Email', 'Inbox'].map((channel) => (
                  <FutureAction key={channel}>
                    {channel + ' · ' + label}
                  </FutureAction>
                ))}
              </div>
            </Row>
          ))}
      </Part>
    )
  if (q.error instanceof ApiError && [403, 404].includes(q.error.status))
    return null
  if (q.error)
    return (
      <button type='button' onClick={() => void q.refetch()}>
        Retry notification settings for {name}
      </button>
    )
  const entries = q.data?.preferences?.filter(
    (p) =>
      p.accountId === account &&
      p.recipientId === recipient &&
      Object.keys(labels).includes(p.category)
  )
  if (!entries?.length) return null
  return (
    <Part
      title={'Notifications · ' + name}
      desc='Security notices always stay on.'
    >
      {entries.map((p) => {
        const label =
          labels[p.category] +
          ' · ' +
          (p.channel === 'email' ? 'Email' : 'Inbox')
        return (
          <Row key={p.category + p.channel} title={label}>
            <Switch
              aria-label={label + ' · ' + name}
              checked={p.enabled}
              disabled={save.isPending || q.isFetching}
              onCheckedChange={(enabled) => save.mutate({ ...p, enabled })}
            />
          </Row>
        )
      })}
      {save.isError && (
        <p role='alert'>
          {save.error instanceof ApiError && save.error.status === 409
            ? 'Your settings changed elsewhere. Check the latest values and try again.'
            : 'Could not save this setting. Try again.'}
        </p>
      )}
    </Part>
  )
}
