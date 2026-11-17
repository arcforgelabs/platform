import { useState } from 'react'
import {
  ArchiveRestore,
  Download,
  EllipsisVertical,
  PowerOff,
  Save,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { toast } from 'sonner'
import {
  useBackUpNow,
  exportLink,
  useDeleteBackups,
  useExportClaw,
  useRestore,
  useSetBackups,
} from '@/lib/backups-api'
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
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'

// Backups just work (Samuel, 11 Nov 2026): every plan has them, on by
// default; the plan sets how long they are kept. The customer may turn them
// off, restore, delete or download. Arc Forge holds the encryption key in
// OpenBao, so there is no key for the customer to keep. Keep the page brief:
// details belong in the docs, not here.
export function Backups() {
  const query = useBackups()
  return (
    <Page title='Backups' description='Encrypted copies of each claw.'>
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

type Ask =
  | { kind: 'restore'; point: BackupPoint }
  | { kind: 'delete'; point?: BackupPoint }

const done = (message: string, after?: () => void) => ({
  onSuccess: () => {
    toast.success(message)
    after?.()
  },
  onError: (e: Error) => toast.error(e.message),
})

function ClawBackupCard({ backups: b }: { backups: ClawBackups }) {
  const set = useSetBackups()
  const now = useBackUpNow()
  const exportClaw = useExportClaw()
  const [ask, setAsk] = useState<Ask | null>(null)
  const close = () => setAsk(null)
  const latest = b.points[0]
  const row = (p: BackupPoint) => (
    <PointRow
      key={p.id}
      point={p}
      busy={!!b.job}
      onRestore={() => setAsk({ kind: 'restore', point: p })}
      onDelete={() => setAsk({ kind: 'delete', point: p })}
    />
  )

  return (
    <Card>
      <CardHeader className='flex flex-row flex-wrap items-start gap-3'>
        <div className='min-w-0'>
          <CardTitle>{b.label}</CardTitle>
          <CardDescription>
            {b.state === 'on'
              ? `Every ${b.every} · kept ${b.keeps}`
              : 'Turned off'}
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
          <div>
            <Button
              disabled={set.isPending}
              onClick={() =>
                set.mutate(
                  { claw: b.claw, on: true },
                  done(`Backups are on for ${b.label}`)
                )
              }
            >
              <ShieldCheck /> Turn on backups
            </Button>
          </div>
        ) : (
          <>
            {b.job && b.job.kind !== 'restore' && (
              <p className='rounded-md border px-3 py-2 text-sm'>
                {jobText[b.job.kind]}
              </p>
            )}
            {b.restore && (
              <p className='rounded-md border px-3 py-2 text-sm'>
                {b.restore.state === 'running'
                  ? 'Restore running. Your claw is back in a few minutes.'
                  : b.restore.state === 'failed'
                    ? 'Restore failed. Your claw runs as it was before.'
                    : 'Restore done.'}
              </p>
            )}
            {latest ? (
              row(latest)
            ) : (
              <p className='text-sm text-muted-foreground'>
                The first backup is running.
              </p>
            )}
            {b.points.length > 1 && (
              <More label={`Older backups (${b.points.length - 1})`}>
                <div className='grid gap-2'>{b.points.slice(1).map(row)}</div>
              </More>
            )}
            <div className='flex flex-wrap gap-2'>
              <Button
                variant='outline'
                size='sm'
                disabled={now.isPending || !!b.job}
                onClick={() =>
                  now.mutate(b.claw, done(`Backup of ${b.label} started`))
                }
              >
                <Save /> Back up now
              </Button>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant='ghost'
                    size='icon'
                    aria-label={`More for ${b.label}`}
                  >
                    <EllipsisVertical />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align='start'>
                  <DropdownMenuItem
                    onSelect={() =>
                      set.mutate(
                        { claw: b.claw, on: false },
                        done(`Backups are off for ${b.label}`)
                      )
                    }
                  >
                    <PowerOff /> Turn off backups
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    variant='destructive'
                    onSelect={() => setAsk({ kind: 'delete' })}
                  >
                    <Trash2 /> Delete all backups
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </>
        )}
        <ExportRow
          backups={b}
          pending={exportClaw.isPending}
          onExport={() =>
            exportClaw.mutate(
              b.claw,
              done(
                'Export started. The download link shows here when it is ready.'
              )
            )
          }
        />
      </CardContent>
      <CardFooter className='text-xs text-muted-foreground'>
        Deleted with the claw if the plan ends.
      </CardFooter>
      {ask?.kind === 'restore' && (
        <RestoreDialog backups={b} point={ask.point} close={close} />
      )}
      {ask?.kind === 'delete' && (
        <DeleteDialog backups={b} point={ask.point} close={close} />
      )}
    </Card>
  )
}

const jobText: Record<NonNullable<ClawBackups['job']>['kind'], string> = {
  on: 'Turning backups on.',
  off: 'Turning backups off.',
  now: 'Backup running.',
  restore: 'Restore running.',
  delete: 'Deleting backups.',
  export: 'Export running.',
}

// Export: a plain stock OpenClaw archive of the claw as it is now. It holds
// the agent data; box keys stay on the box. The link works for one day.
function ExportRow({
  backups: b,
  pending,
  onExport,
}: {
  backups: ClawBackups
  pending: boolean
  onExport: () => void
}) {
  const e = b.export
  return (
    <div className='flex flex-wrap items-center gap-2 border-t pt-3 text-sm'>
      <span className='text-muted-foreground'>
        {!e || e.state === 'expired'
          ? 'Export a copy you can keep or move to another host.'
          : e.state === 'done'
            ? `Export ready · ${since(e.at)}`
            : e.state === 'failed'
              ? 'Export failed. Try again.'
              : 'Export running.'}
      </span>
      {e?.state === 'done' ? (
        <Button asChild variant='outline' size='sm' className='ms-auto'>
          <a href={exportLink(b.claw, e.id)} download>
            <Download /> Download
          </a>
        </Button>
      ) : (
        <Button
          variant='outline'
          size='sm'
          className='ms-auto'
          disabled={pending || !!b.job}
          onClick={onExport}
        >
          <Download /> Export
        </Button>
      )}
    </div>
  )
}

function PointRow({
  point,
  busy,
  onRestore,
  onDelete,
}: {
  point: BackupPoint
  busy: boolean
  onRestore: () => void
  onDelete: () => void
}) {
  const at = when(point.at)
  return (
    <div className='flex flex-wrap items-center gap-2 text-sm'>
      <span className='font-medium tabular-nums'>{at}</span>
      <span className='text-muted-foreground'>
        {since(point.at)}
        {point.kind === 'before-restore' && ' · made before a restore'}
        {point.kind === 'manual' && ' · made by you'}
      </span>
      <Button
        variant='outline'
        size='sm'
        className='ms-auto'
        disabled={busy}
        onClick={onRestore}
        aria-label={`Restore ${at}`}
      >
        <ArchiveRestore /> Restore
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant='ghost' size='icon' aria-label={`More for ${at}`}>
            <EllipsisVertical />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end'>
          <DropdownMenuItem
            variant='destructive'
            disabled={busy}
            onSelect={onDelete}
          >
            <Trash2 /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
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
            Changes made after it are replaced. A backup of the claw as it is
            now is made first.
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
                { claw: b.claw, point: point.id, confirm: typed.trim() },
                done(`Restore of ${b.label} started`, close)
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

// One backup, or all of them. Deleted backups cannot come back.
function DeleteDialog({
  backups: b,
  point,
  close,
}: {
  backups: ClawBackups
  point?: BackupPoint
  close: () => void
}) {
  const del = useDeleteBackups()
  return (
    <AlertDialog open onOpenChange={(open) => !open && close()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {point
              ? `Delete the backup from ${when(point.at)}?`
              : `Delete all backups of ${b.label}?`}
          </AlertDialogTitle>
          <AlertDialogDescription>
            {point
              ? 'This cannot be undone.'
              : 'This cannot be undone. Backups turn off.'}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <Button
            variant='destructive'
            disabled={del.isPending}
            onClick={() =>
              del.mutate(
                { claw: b.claw, point: point?.id },
                done(point ? 'Backup deleted' : 'All backups deleted', close)
              )
            }
          >
            Delete
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
