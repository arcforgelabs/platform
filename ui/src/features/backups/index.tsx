import { useState } from 'react'
import { ArchiveRestore, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { useRestore, useTurnOnBackups } from '@/lib/backups-api'
import {
  type BackupPoint,
  type ClawBackups,
  useBackups,
} from '@/lib/console-api'
import { since } from '@/lib/format'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'

// Backups just work (Samuel, 11 Nov 2026): the customer turns them on and
// picks a point to restore. Arc Forge holds the encryption key in OpenBao,
// so there is no key or secret for the customer to keep.
export function Backups() {
  const query = useBackups()
  return (
    <Page
      title='Backups'
      description='Encrypted copies of each claw. Restore one when you need it.'
    >
      <QueryView query={query} what='Backups'>
        {(items) => (
          <div className='grid max-w-3xl gap-4'>
            {items.map((b) => (
              <ClawBackupCard key={b.claw} backups={b} />
            ))}
          </div>
        )}
      </QueryView>
    </Page>
  )
}

const when = (iso: string) =>
  new Date(iso).toLocaleString('en-AU', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })

function ClawBackupCard({ backups: b }: { backups: ClawBackups }) {
  const turnOn = useTurnOnBackups()
  const [restoring, setRestoring] = useState<BackupPoint | null>(null)
  const latest = b.points[0]

  return (
    <Card>
      <CardHeader className='flex flex-row flex-wrap items-start gap-3'>
        <div className='min-w-0'>
          <CardTitle>{b.label}</CardTitle>
          <CardDescription>
            {b.state === 'on'
              ? `Every ${b.every}. Keeps ${b.keeps}.`
              : 'No backups yet.'}
          </CardDescription>
        </div>
        <Badge
          variant={b.state === 'on' ? 'default' : 'outline'}
          className='ms-auto'
        >
          {b.state === 'on' ? 'On' : 'Off'}
        </Badge>
      </CardHeader>
      <CardContent className='grid gap-3'>
        {b.state === 'off' ? (
          <div className='flex flex-wrap items-center gap-3'>
            <Button
              disabled={turnOn.isPending}
              onClick={() =>
                turnOn.mutate(b.claw, {
                  onSuccess: () =>
                    toast.success(`Backups are on for ${b.label}`),
                  onError: (e) => toast.error(e.message),
                })
              }
            >
              <ShieldCheck />
              {b.included ? 'Turn on backups' : 'Add backups to my plan'}
            </Button>
            <span className='text-sm text-muted-foreground'>
              {b.included
                ? 'Included in your plan.'
                : 'Added to your next invoice. The first backup starts at once.'}
            </span>
          </div>
        ) : (
          <>
            {b.restore && (
              <p className='rounded-md border px-3 py-2 text-sm'>
                {b.restore.state === 'running'
                  ? 'Restore running. Your claw is back in a few minutes.'
                  : 'Restore done.'}
              </p>
            )}
            {latest ? (
              <PointRow point={latest} onRestore={() => setRestoring(latest)} />
            ) : (
              <p className='text-sm text-muted-foreground'>
                The first backup is running.
              </p>
            )}
            {b.points.length > 1 && (
              <More label={`Older backups (${b.points.length - 1})`}>
                <div className='grid gap-2'>
                  {b.points.slice(1).map((p) => (
                    <PointRow
                      key={p.id}
                      point={p}
                      onRestore={() => setRestoring(p)}
                    />
                  ))}
                </div>
              </More>
            )}
          </>
        )}
      </CardContent>
      {restoring && (
        <RestoreDialog
          backups={b}
          point={restoring}
          close={() => setRestoring(null)}
        />
      )}
    </Card>
  )
}

function PointRow({
  point,
  onRestore,
}: {
  point: BackupPoint
  onRestore: () => void
}) {
  return (
    <div className='flex flex-wrap items-center gap-3 text-sm'>
      <span className='font-medium tabular-nums'>{when(point.at)}</span>
      <span className='text-muted-foreground'>
        {since(point.at)}
        {point.kind === 'before-restore' && ' · made before a restore'}
      </span>
      <Button
        variant='outline'
        size='sm'
        className='ms-auto'
        onClick={onRestore}
        aria-label={`Restore ${when(point.at)}`}
      >
        <ArchiveRestore /> Restore
      </Button>
    </div>
  )
}

// GitHub-style retype check: a restore replaces the claw's current state.
function RestoreDialog({
  backups: b,
  point,
  close,
}: {
  backups: ClawBackups
  point: BackupPoint
  close: () => void
}) {
  const restore = useRestore()
  const [typed, setTyped] = useState('')
  const ok = typed.trim() === b.label
  return (
    <AlertDialog open onOpenChange={(open) => !open && close()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            Restore {b.label} to {when(point.at)}?
          </AlertDialogTitle>
          <AlertDialogDescription>
            The claw goes back to this backup. Chats, memory and settings made
            after it are replaced. First, a new backup of the claw as it is now
            is made, so you can go back.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className='grid gap-2'>
          <Label htmlFor='restore-confirm'>Type {b.label} to confirm</Label>
          <Input
            id='restore-confirm'
            autoComplete='off'
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
          />
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <Button
            variant='destructive'
            disabled={!ok || restore.isPending}
            onClick={() =>
              restore.mutate(
                { claw: b.claw, point: point.id },
                {
                  onSuccess: () => {
                    toast.success(`Restore of ${b.label} started`)
                    close()
                  },
                  onError: (e) => toast.error(e.message),
                }
              )
            }
          >
            Restore
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
