import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Ellipsis, Unplug, Power } from 'lucide-react'
import { toast } from 'sonner'
import {
  localGatewayRequest,
  localGatewaysPath,
  localGatewaysQuery,
  type SelfHostedGateway,
} from '@/lib/local-gateways-api'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
  AlertDialogAction,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { type states } from './agent-labels'
import { AgentCardFrame, Corner, artworkControl } from './claw-card'

export function SelfHostedCard({
  gateway,
  status,
  row = false,
}: {
  gateway: SelfHostedGateway
  status: keyof typeof states
  row?: boolean
}) {
  const { account, name, id, remote } = gateway
  const path = `${localGatewaysPath(account)}/${encodeURIComponent(id)}`
  const client = useQueryClient()
  const [confirm, setConfirm] = useState(false)
  const change = useMutation({
    mutationFn: (
      action: 'disconnect' | { enabled: boolean; revision: number }
    ) =>
      action === 'disconnect'
        ? localGatewayRequest(path, 'DELETE')
        : localGatewayRequest(`${path}/remote`, 'PUT', action),
    onError: (error) => toast.error(error.message),
    onSettled: () =>
      client.invalidateQueries({
        queryKey: localGatewaysQuery(account).queryKey,
      }),
  })
  const actions = gateway.owner && (
    <Corner split={!row} at='end-4'>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button
            variant='outline'
            size='icon'
            className={artworkControl}
            disabled={change.isPending}
            aria-label={`More for ${name}`}
          >
            <Ellipsis />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end'>
          {remote?.canManage && (
            <DropdownMenuItem
              onSelect={() =>
                change.mutate({
                  enabled: !remote.enabled,
                  revision: remote.revision,
                })
              }
            >
              <Power />
              {remote.enabled ? 'Pause remote access' : 'Enable remote access'}
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => setConfirm(true)}>
            <Unplug />
            Disconnect
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </Corner>
  )
  return (
    <>
      <AgentCardFrame
        claw={{ name: id, account, label: name, url: `${path}/open` }}
        layout={row ? 'row' : 'poster'}
        details
        canOpen={
          status === 'ready' &&
          remote?.canOpen === true &&
          !change.isPending &&
          !(
            change.isSuccess &&
            (change.variables === 'disconnect' ||
              change.variables.revision === remote.revision)
          )
        }
        actions={actions}
      />
      {gateway.owner && (
        <AlertDialog open={confirm} onOpenChange={setConfirm}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                Disconnect {name} from {gateway.accountName}?
              </AlertDialogTitle>
              <AlertDialogDescription>
                This removes the agent from this account and revokes remote
                access. The Gateway keeps running and its data stays on your
                computer. You’ll need to pair it again to reconnect.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction onClick={() => change.mutate('disconnect')}>
                Disconnect
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}
    </>
  )
}
