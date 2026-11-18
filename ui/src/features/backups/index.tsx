import { useState } from 'react'
import { Link, useSearch } from '@tanstack/react-router'
import {
  Copy,
  Download,
  EllipsisVertical,
  PowerOff,
  Save,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react'
import { toast } from 'sonner'
import {
  useBackUpNow,
  exportLink,
  useDeleteBackups,
  useExportClaw,
  useImportClaw,
  useSetBackups,
} from '@/lib/backups-api'
import {
  type BackupPoint,
  type ClawBackups,
  type ImportReport,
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
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'

// Backups just work (Samuel, 11 Nov 2026): every plan has them, on by
// default; the plan sets how long they are kept. The customer may turn them
// off, back up now or export; Arc Forge support restores in V0. Arc Forge holds the
// encryption key in OpenBao, so there is no key for the customer to keep. Keep the page brief:
// details belong in the docs, not here.
export function Backups() {
  const query = useBackups()
  const { agent } = useSearch({ strict: false }) as { agent?: string }
  return (
    <Page title='Backups' description='Encrypted copies of each claw.'>
      <QueryView query={query} what='Backups'>
        {(items) => {
          const shown = agent ? items.filter((b) => b.claw === agent) : items
          return (
            <div className='grid max-w-3xl gap-4'>
              {agent && (
                <Link
                  to='/backups'
                  className='text-sm text-muted-foreground hover:text-foreground'
                >
                  Show the backups of all agents
                </Link>
              )}
              {shown.map((b) => (
                <ClawBackupCard key={b.claw} backups={b} />
              ))}
            </div>
          )
        }}
      </QueryView>
    </Page>
  )
}

const when = (iso: string) =>
  new Date(iso).toLocaleString('en-AU', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })

// Restore is not in the console in V0 (Samuel, 17 November 2026): Arc Forge
// support restores by hand in V0.5; automatic restore is V1.
type Ask = { kind: 'delete'; point?: BackupPoint } | { kind: 'import' }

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
            {b.job && b.job.kind !== 'restore' && b.job.kind !== 'import' && (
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
            <p className='text-sm text-muted-foreground'>
              To restore a backup, contact Arc Forge support with its time.
            </p>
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
        <ImportRow backups={b} onImport={() => setAsk({ kind: 'import' })} />
      </CardContent>
      <CardFooter className='text-xs text-muted-foreground'>
        Deleted with the claw if the plan ends.
      </CardFooter>
      {ask?.kind === 'delete' && (
        <DeleteDialog backups={b} point={ask.point} close={close} />
      )}
      {ask?.kind === 'import' && <ImportDialog backups={b} close={close} />}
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
  update: 'OpenClaw update running. A backup can start when it ends.',
  import: 'Import running. Your claw is back in a few minutes.',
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

// Import (V0, Samuel 17 November 2026): an agent from a stock OpenClaw
// backup file lands in its own claw, so it replaces this claw's agent. A
// safety backup comes first; the report has names and counts only.
function ImportRow({
  backups: b,
  onImport,
}: {
  backups: ClawBackups
  onImport: () => void
}) {
  const i = b.import
  const open =
    i &&
    (i.state === 'uploading' || i.state === 'queued' || i.state === 'running')
  return (
    <div className='grid gap-2 border-t pt-3 text-sm'>
      <div className='flex flex-wrap items-center gap-2'>
        <span className='text-muted-foreground'>
          {open
            ? jobText.import
            : i?.state === 'done'
              ? `Agent imported · ${since(i.at)}`
              : i?.state === 'failed'
                ? 'Import failed. Your claw runs as it was before.'
                : 'Bring in an agent from an OpenClaw backup file.'}
        </span>
        <Button
          variant='outline'
          size='sm'
          className='ms-auto'
          disabled={!!b.job || !!open}
          onClick={onImport}
        >
          <Upload /> Import
        </Button>
      </div>
      {i?.report && !open && <ImportResult report={i.report} />}
    </div>
  )
}

function ImportResult({ report: r }: { report: ImportReport }) {
  if (r.result !== 'ok')
    return r.reason ? (
      <p className='text-muted-foreground'>Reason: {r.reason}.</p>
    ) : null
  return (
    <ul className='grid gap-1 text-muted-foreground'>
      {r.imported && <li>Agent: {r.imported}</li>}
      {!!r.plugins?.length && (
        <li>Plugins to install again: {r.plugins.join(', ')}</li>
      )}
      {!!r.channels?.length && (
        <li>Channels to check or pair again: {r.channels.join(', ')}</li>
      )}
    </ul>
  )
}

// The steps a person gives their own OpenClaw agent: stock commands only
// (OpenClaw docs/cli/backup.md and docs/install/migrating.md).
export const EXPORT_PROMPT = `Make a backup file of yourself that I can import into Arc Forge. Use only stock OpenClaw commands.
1. Run "openclaw agents list". Tell me your agent id. An import brings exactly one agent.
2. Run "openclaw backup create --dry-run --json". Every part must be inside the state folder (~/.openclaw). If your workspace or config is outside it, stop and tell me.
3. Run "openclaw backup create --verify --output ~/Backups/openclaw".
4. Tell me the path and the size of the new .tar.gz file. Do not open or change it.`

function ImportDialog({
  backups: b,
  close,
}: {
  backups: ClawBackups
  close: () => void
}) {
  const imp = useImportClaw()
  const [file, setFile] = useState<File | null>(null)
  const [sent, setSent] = useState(0)
  const tooBig = !!file && file.size > 5 * 1024 ** 3
  const copy = () =>
    navigator.clipboard
      .writeText(EXPORT_PROMPT)
      .then(() => toast.success('Steps copied'))
      .catch(() => toast.error('Could not copy. Select the text instead.'))
  return (
    <AlertDialog open onOpenChange={(o) => !o && !imp.isPending && close()}>
      <AlertDialogContent className='max-w-lg'>
        <AlertDialogHeader>
          <AlertDialogTitle>Import an agent into {b.label}</AlertDialogTitle>
          <AlertDialogDescription>
            The agent in the file replaces the agent of this claw. A backup of
            this claw is made first. The file holds the agent's sign-ins and
            keys: keep it private.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className='grid gap-2 text-sm'>
          <p className='font-medium'>1. Ask your agent to make the file</p>
          <pre className='max-h-40 overflow-auto rounded-md border bg-muted p-2 text-xs whitespace-pre-wrap'>
            {EXPORT_PROMPT}
          </pre>
          <div>
            <Button variant='outline' size='sm' onClick={copy}>
              <Copy /> Copy the steps
            </Button>
          </div>
          <label className='mt-2 font-medium' htmlFor={`import-${b.claw}`}>
            2. Choose the .tar.gz file
          </label>
          <input
            id={`import-${b.claw}`}
            type='file'
            accept='.tar.gz,application/gzip'
            disabled={imp.isPending}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {tooBig && (
            <p className='text-destructive'>The file is larger than 5 GB.</p>
          )}
          {imp.isPending && file && (
            <p className='text-muted-foreground'>
              Sending {Math.floor((sent / file.size) * 100)}%
            </p>
          )}
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={imp.isPending}>Cancel</AlertDialogCancel>
          <Button
            disabled={!file || tooBig || imp.isPending}
            onClick={() =>
              file &&
              imp.mutate(
                { claw: b.claw, file, onProgress: setSent },
                done(
                  'Import started. The result shows here when it is done.',
                  close
                )
              )
            }
          >
            <Upload /> Replace the agent
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function PointRow({
  point,
  busy,
  onDelete,
}: {
  point: BackupPoint
  busy: boolean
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
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant='ghost'
            size='icon'
            className='ms-auto'
            aria-label={`More for ${at}`}
          >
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
