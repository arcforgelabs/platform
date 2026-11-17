import { Download, Ellipsis } from 'lucide-react'
import { toast } from 'sonner'
import { type Claw } from '@/lib/api'
import { useExportClaw } from '@/lib/backups-api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { OpenClawMark } from '@/components/openclaw-mark'
import { PixelIcon } from '@/components/pixel-icon'

// As the Blacksmith console's tiles and Run History rows: a pixel icon made
// from the agent's name, the name, a status tag, the address and version in
// mono chips, Open (Export is in its more menu), and a dashed status line at the foot (the
// same line as the sidebar's live box). Open is outlined: Create agent is
// the page's one coloured action.
export function ClawCard({ claw }: { claw: Claw }) {
  const online = claw.status === 'online'
  return (
    <Card className='gap-0 overflow-hidden py-0'>
      <div className='flex items-start gap-4 p-5 pb-4'>
        <div className='flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-strong'>
          <PixelIcon name={claw.name} className='size-9' />
        </div>
        <div className='min-w-0 flex-1'>
          <div className='flex items-start gap-2'>
            <h3 className='truncate text-lg leading-tight font-normal text-strong'>
              {claw.label}
            </h3>
            <ClawStatus claw={claw} />
          </div>
          <div className='mt-2 flex flex-wrap gap-1.5'>
            <Chip>{new URL(claw.url).host}</Chip>
            {claw.version && <Chip>v{claw.version}</Chip>}
          </div>
        </div>
      </div>
      <div className='flex gap-2 px-5 pb-4'>
        <ClawActions claw={claw} />
      </div>
      {claw.status && (
        <div
          aria-hidden
          className={cn(
            'h-[3px] opacity-80',
            online
              ? 'bg-[repeating-linear-gradient(90deg,var(--color-ok)_0_6px,transparent_6px_8px)]'
              : 'bg-[repeating-linear-gradient(90deg,var(--color-warn)_0_6px,transparent_6px_8px)]'
          )}
        />
      )}
    </Card>
  )
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className='max-w-full truncate rounded-[5px] border px-1.5 py-px font-mono text-[11px] text-muted-foreground'>
      {children}
    </span>
  )
}

// A small tag, as Blacksmith's "Peak" and "Coming soon" tags.
export function ClawStatus({ claw }: { claw: Claw }) {
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <span
      className='ms-auto flex shrink-0 items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs text-strong capitalize'
      title={claw.version ? `Version ${claw.version}` : undefined}
    >
      <span
        aria-hidden
        className={cn('size-1.5 rounded-full', online ? 'bg-ok' : 'bg-warn')}
      />
      {claw.status}
    </span>
  )
}

// Open is the one action on the card, with the OpenClaw lobster. Export and
// later actions sit in the "more" menu, so they do not compete with Open.
export function ClawActions({
  claw,
  grow = true,
}: {
  claw: Claw
  grow?: boolean
}) {
  const exportClaw = useExportClaw()
  return (
    <>
      {/* As the Home card's Open: a dark pill with the accent lobster and
          accent text. */}
      <Button
        asChild
        className={cn(
          'rounded-full border border-primary/25 bg-background px-5 text-primary hover:bg-primary/10',
          grow && 'min-w-32'
        )}
      >
        <a href={claw.url} target='_blank' rel='noopener noreferrer'>
          <OpenClawMark className='size-4' /> Open
        </a>
      </Button>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button
            variant='ghost'
            size='icon'
            className={cn('rounded-full', grow && 'ms-auto')}
            aria-label={`More for ${claw.label}`}
          >
            <Ellipsis />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end'>
          <DropdownMenuItem
            disabled={exportClaw.isPending}
            onSelect={() =>
              exportClaw.mutate(claw.name, {
                onSuccess: () =>
                  toast.success(
                    'Export started. The download link shows on the Backups page.'
                  ),
                onError: (e) => toast.error(e.message),
              })
            }
          >
            <Download /> Export a backup
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </>
  )
}
