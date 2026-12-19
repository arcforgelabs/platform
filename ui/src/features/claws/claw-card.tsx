import { useRef, useState } from 'react'
import {
  Archive,
  ArchiveRestore,
  Ellipsis,
  LifeBuoy,
  Maximize2,
  Smile,
  Trash2,
} from 'lucide-react'
import { agentPalette } from '@/lib/agent-palette'
import {
  type AgentPicture,
  useAgentPicture,
  useBlobMotion,
} from '@/lib/agent-picture'
import { lineColor } from '@/lib/agent-status'
import { type Check, CHECKS_MAX, type Claw, demo, useMe } from '@/lib/api'
import { useBackups, useBoxRemoval, useBoxResizes } from '@/lib/console-api'
import { ago } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { AgentAvatar } from '@/components/agent-avatar'
import { AsciiArt } from '@/components/ascii-art'
import { mascotOf } from '@/components/mascots'
import { OpenClawMark } from '@/components/openclaw-mark'
import { PixelRain, type Pointer } from '@/components/pixel-rain'
import { ContactSupport } from '@/features/support/new-request'
import { AgentName } from './agent-name'
import { ArchiveBox } from './archive-box'
import { DeleteBox } from './delete-box'
import { MascotPicker } from './mascot-picker'
import { ResizeBox } from './resize-box'

const OPEN_AGENT =
  'group/open relative z-[2] flex h-8 shrink-0 items-center rounded-full border bg-muted/40 px-[7px] text-muted-foreground transition-colors duration-200 outline-none'

// The status line under the picture (Samuel, 24 Nov 2026): a timeline of the
// box's latest checks in a fixed number of marks, newest on the right. Green
// is online, yellow is "could not tell", red is offline. Marks with no check
// yet are grey, so every card always shows the same count. Each new check
// takes the right-hand mark and the older ones step left. An agent with no
// checks yet shows its single status, if any.
function StatusStrip({
  claw,
  row,
  preview,
  naming,
}: {
  claw: Claw
  row: boolean
  preview: boolean
  naming: boolean
}) {
  if (claw.archive && claw.archive !== 'available') return null
  const checks: Check[] =
    claw.checks && claw.checks.length > 0
      ? claw.checks.slice(-CHECKS_MAX)
      : !preview && claw.status
        ? [{ at: '', state: claw.status === 'online' ? 'ok' : 'down' }]
        : []
  if (!preview && checks.length === 0) return null
  const empty = CHECKS_MAX - checks.length
  return (
    <div
      aria-hidden
      className={cn(
        'flex h-[3px] gap-[2px] opacity-80',
        row && 'absolute inset-x-0 bottom-0'
      )}
    >
      {Array.from({ length: CHECKS_MAX }, (_, i) => {
        const c = i < empty ? undefined : checks[i - empty]
        const newest = i === CHECKS_MAX - 1
        return (
          <span
            // The newest mark is keyed by its time, so it alone fades in (in
            // steps, as all console motion) when a check arrives.
            key={newest ? `new-${c?.at}` : i}
            style={naming ? { animationDelay: `${i * 100}ms` } : undefined}
            className={cn(
              'min-w-0 flex-1',
              c ? lineColor[c.state] : 'bg-muted-foreground/25',
              naming &&
                'motion-safe:animate-[naming-strip_4s_ease-in-out_infinite_both]',
              newest && c && 'animate-[check-in_450ms_steps(3)]'
            )}
          />
        )
      })}
    </div>
  )
}

// The last backup of this agent, as "2 h", or undefined.
function LastBackup({ name }: { name: string }) {
  const { data } = useBackups()
  const times = data
    ?.find((b) => b.claw === name)
    ?.points.map((p) => p.at)
    .sort()
  const last = times?.[times.length - 1]
  return last ? `Last backup ${ago(last)} ago` : 'No backup yet'
}

// Whether the person manages this agent (an Owner or
// Admin: the Backups list holds only those agents).
function useUpdateState(name: string) {
  const { data } = useBackups()
  const box = data?.find((b) => b.claw === name)
  return { managed: Boolean(box) }
}

// The card picture, as Settings, Appearance sets it. ASCII art and the pixel
// mascot come from the agent's name; Lobsterdex is the agent's assigned
// lobster on its shell colour. The OpenClaw profile picture is not readable
// yet, so it shows the ASCII art. In every layout the pixel mascot gets
// the hover rain (PixelRain).
function CardPicture({
  claw,
  picture,
  row,
  tall = false,
  hover,
  pointer,
  children,
}: {
  claw: Claw
  picture: AgentPicture
  row: boolean
  tall?: boolean
  hover: boolean
  pointer: React.RefObject<Pointer>
  children: React.ReactNode
}) {
  const lobster = picture === 'lobsterdex'
  const drift = useBlobMotion() === 'drift'
  return (
    <div
      style={
        lobster
          ? {
              backgroundColor:
                'color-mix(in srgb, ' +
                agentPalette(claw).shell +
                ' 10%, transparent)',
            }
          : undefined
      }
      className={cn(
        'relative flex items-center justify-center overflow-hidden',
        lobster
          ? ''
          : picture === 'pixel'
            ? 'bg-primary/10 text-primary'
            : 'bg-primary/5 text-primary/70',
        row ? 'h-32 shrink-0 sm:w-40' : tall ? 'h-56' : 'h-36'
      )}
    >
      {lobster ? (
        <AgentAvatar claw={claw} className={row ? 'size-14' : 'size-24'} />
      ) : picture === 'pixel' ? (
        <PixelRain
          mascot={mascotOf(claw)}
          active={hover}
          pointer={pointer}
          sprite={row ? 5 : 7}
          className='absolute inset-0'
        />
      ) : (
        <AsciiArt
          seed={claw.name}
          drift={drift}
          className='absolute inset-0 flex items-center justify-center [mask-image:radial-gradient(ellipse_at_center,black_55%,transparent_100%)]'
        />
      )}
      {children}
    </div>
  )
}

// The agent card: generated ASCII art from the agent's name on a faint accent
// band (Samuel, 24 Nov 2026: one consistent style, the Lobsterdex art moves to
// a small avatar beside the name), with the status tag;
// a dashed live strip under the band; then the name, address, version, last
// backup, and Open. Picked by Samuel on
// 17 Nov 2026 from three drafts.
export function ClawCard({
  claw,
  layout = 'poster',
  preview = false,
  previewName,
}: {
  claw: Claw
  // feature: the poster with a taller picture, for the main agent on Home.
  layout?: 'poster' | 'row' | 'feature'
  preview?: boolean
  previewName?: { control: React.ReactNode; message: React.ReactNode }
}) {
  const row = layout === 'row'
  const { data: me } = useMe()
  const canRename =
    !preview &&
    (demo ||
      me?.accounts?.some(
        (account) =>
          account.id === claw.account &&
          (account.role === 'owner' || account.role === 'admin')
      ) === true)
  const picture = useAgentPicture()
  const [hover, setHover] = useState(false)
  const pointer = useRef<Pointer>({ x: 0.5, y: 0.5, at: 0, inside: false })
  return (
    <Card
      role={preview ? 'figure' : undefined}
      aria-label={preview ? 'Agent preview' : undefined}
      onPointerEnter={() => {
        pointer.current.inside = true
        setHover(true)
      }}
      onPointerLeave={() => {
        pointer.current.inside = false
        setHover(false)
      }}
      // On the Card, so the mascot follows the pointer anywhere on the card
      // (Samuel, 24 Nov 2026).
      onPointerMove={(e) => {
        const pic = e.currentTarget.querySelector('canvas[data-mascot]')
        if (!pic) return
        const r = pic.getBoundingClientRect()
        pointer.current.x = (e.clientX - r.left) / r.width
        pointer.current.y = (e.clientY - r.top) / r.height
        pointer.current.at = performance.now()
      }}
      onFocus={() => setHover(true)}
      onBlur={() => setHover(false)}
      className={cn(
        'group/card relative gap-0 overflow-hidden py-0 transition-colors hover:border-foreground/20',
        row && 'sm:flex-row'
      )}
    >
      <CardPicture
        claw={claw}
        picture={picture}
        row={row}
        tall={layout === 'feature'}
        hover={hover}
        pointer={pointer}
      >
        {/* The more menu at the top right, shown on hover or focus. */}
        {!row && (
          <div className='absolute inset-0'>
            {preview ? (
              <Corner split at='end-4'>
                <Button
                  variant='outline'
                  size='icon'
                  className='rounded-full'
                  aria-label={`More for ${claw.label}`}
                  disabled
                >
                  <Ellipsis />
                </Button>
              </Corner>
            ) : (
              <ClawActions claw={claw} split />
            )}
          </div>
        )}
      </CardPicture>
      <StatusStrip
        claw={claw}
        row={row}
        preview={preview}
        naming={!!previewName}
      />
      <div
        className={cn(
          row
            ? 'flex min-w-0 flex-1 flex-wrap items-center gap-x-6 gap-y-3 p-4'
            : 'p-5',
          preview && (previewName ? 'min-h-[10.875rem]' : 'min-h-[9.375rem]')
        )}
      >
        <div className={cn('min-w-0', row && 'flex-1')}>
          <div className='flex min-w-0 items-center gap-3'>
            {/* Only this button opens the agent; the card does not
                (Samuel, 25 Nov 2026). At rest the grey OpenClaw mark; on
                card hover, keyboard focus, or touch it says Open. */}
            {preview ? (
              <button
                type='button'
                disabled
                aria-label={`Open ${claw.label}`}
                className={cn(OPEN_AGENT, 'opacity-60')}
              >
                <OpenClawMark outline className='size-4 shrink-0' />
              </button>
            ) : (
              (!claw.archive || claw.archive === 'available') && (
                <a
                  href={claw.url}
                  target='_blank'
                  rel='noopener noreferrer'
                  aria-label={`Open ${claw.label}`}
                  className={cn(
                    OPEN_AGENT,
                    'group-hover/card:border-primary/60 group-hover/card:bg-primary/15 group-hover/card:text-primary focus-visible:border-primary/60 focus-visible:bg-primary/15 focus-visible:text-primary'
                  )}
                >
                  <OpenClawMark outline className='size-4 shrink-0' />
                  <span
                    aria-hidden
                    className='max-w-0 overflow-hidden text-sm font-medium whitespace-nowrap opacity-0 transition-all duration-200 group-hover/card:ms-1.5 group-hover/card:me-1 group-hover/card:max-w-16 group-hover/card:opacity-100 group-focus-visible/open:ms-1.5 group-focus-visible/open:me-1 group-focus-visible/open:max-w-16 group-focus-visible/open:opacity-100 [@media(hover:none)]:ms-1.5 [@media(hover:none)]:me-1 [@media(hover:none)]:max-w-16 [@media(hover:none)]:opacity-100'
                  >
                    Open
                  </span>
                </a>
              )
            )}
            {previewName ? (
              previewName.control
            ) : (
              <AgentName
                claw={claw}
                canRename={canRename}
                className={row ? 'text-lg' : 'text-xl'}
              />
            )}
            {row && <ClawStatus claw={claw} preview={preview} />}
          </div>
          {previewName?.message}
          {claw.nameUpdate && (
            <p className='mt-1 text-xs text-muted-foreground' role='status'>
              {claw.nameUpdate.state === 'failed'
                ? `OpenClaw could not save “${claw.nameUpdate.target}”.`
                : `Waiting for OpenClaw to save “${claw.nameUpdate.target}”.`}
            </p>
          )}
          {!preview && (
            <p className='mt-1 truncate font-mono text-xs text-muted-foreground'>
              {new URL(claw.url).host}
              {claw.version && ` · v${claw.version}`}
            </p>
          )}
          <p className='mt-1 text-xs text-muted-foreground'>
            {preview ? 'No backup yet' : <LastBackup name={claw.name} />}
          </p>
        </div>
        <div
          className={cn(
            'flex max-w-full flex-wrap items-center gap-2',
            row ? 'w-full sm:w-auto' : 'mt-4'
          )}
        >
          {row && !preview && <ClawActions claw={claw} />}
          {(!row || (claw.archive && claw.archive !== 'available')) && (
            <ClawStatus claw={claw} preview={preview} />
          )}
        </div>
      </div>
    </Card>
  )
}

// A small tag, as Blacksmith's "Peak" and "Coming soon" tags.
export function ClawStatus({
  claw,
  preview = false,
}: {
  claw: Claw
  preview?: boolean
}) {
  const archiveLabel = {
    archiving: 'Archiving',
    archived: 'Archived',
    unarchiving: 'Unarchiving',
    'archive-blocked': 'Archive interrupted',
    'archive-cancelling': 'Cancelling archive',
    'archive-cancel-blocked': 'Archive cancellation interrupted',
    'restore-blocked': 'Unarchive interrupted',
  } as const
  if (claw.archive && claw.archive !== 'available')
    return (
      <span className='rounded-md border px-2 py-0.5 text-xs'>
        {archiveLabel[claw.archive]}
      </span>
    )
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <span
      className={cn(
        'flex shrink-0 items-center gap-1.5 rounded-md border bg-background/80 px-2 py-0.5 text-xs text-strong backdrop-blur-sm',
        !preview && 'capitalize'
      )}
      title={claw.version ? `Version ${claw.version}` : undefined}
    >
      <span
        aria-hidden
        className={cn(
          'size-1.5 rounded-full',
          preview ? 'bg-muted-foreground' : online ? 'bg-ok' : 'bg-warn'
        )}
      />
      {claw.status}
    </span>
  )
}

// On the poster card each action sits in a top corner of the picture.
function Corner({
  split,
  at,
  children,
}: {
  split: boolean
  at: string
  children: React.ReactNode
}) {
  return split ? (
    <span
      className={cn(
        'absolute top-4 z-[2] opacity-0 transition-opacity group-focus-within/card:opacity-100 group-hover/card:opacity-100 has-[[data-state=open]]:opacity-100 [@media(hover:none)]:opacity-100',
        at
      )}
    >
      {children}
    </span>
  ) : (
    <span className='relative z-[2]'>{children}</span>
  )
}

// The three-dot menu (Samuel, 25 Nov 2026): Contact support for everyone on
// the agent; Change avatar for an Owner or Admin; Delete box for the
// account Owner (platform#1026). Staff access to the box is
// not set from this menu. The Open button opens the agent.
export function ClawActions({
  claw,
  split = false,
}: {
  claw: Claw
  // On the poster card: the menu sits in the picture's top corner.
  split?: boolean
}) {
  const { managed } = useUpdateState(claw.name)
  const { data: me } = useMe()
  const owner =
    Boolean(claw.account) &&
    me?.accounts?.some((a) => a.id === claw.account && a.role === 'owner')
  // Delete box shows only while the delete is open and the box has no ask.
  const removal = useBoxRemoval(claw.name, Boolean(owner))
  const active = !claw.archive || claw.archive === 'available'
  const canDelete =
    owner && active && removal.isSuccess && removal.data === null
  // Resize box shows only when a bigger size is on sale and no resize or
  // delete of the box is open.
  const resizes = useBoxResizes(claw.name, Boolean(owner))
  const sizes = resizes.data?.sizes ?? []
  const openResize =
    resizes.data?.resize && resizes.data.resize.state !== 'resized'
  const canResize = canDelete && sizes.length > 0 && !openResize
  const [supportOpen, setSupportOpen] = useState(false)
  const [avatarOpen, setAvatarOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [resizeOpen, setResizeOpen] = useState(false)
  const [archiveOpen, setArchiveOpen] = useState(false)
  const [cancelArchiveOpen, setCancelArchiveOpen] = useState(false)
  const archiveAction =
    owner &&
    claw.archive &&
    !removal.data &&
    !openResize &&
    claw.archive !== 'archiving' &&
    claw.archive !== 'unarchiving' &&
    claw.archive !== 'archive-cancelling' &&
    claw.archive !== 'archive-cancel-blocked'
  const unarchive =
    claw.archive === 'archived' || claw.archive === 'restore-blocked'
  const menuButton = useRef<HTMLButtonElement>(null)
  const backToMenu = (e: Event) => {
    e.preventDefault()
    menuButton.current?.focus()
  }
  return (
    <>
      <Corner split={split} at='end-4'>
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <Button
              ref={menuButton}
              variant='outline'
              size='icon'
              className='rounded-full'
              aria-label={`More for ${claw.label}`}
            >
              <Ellipsis />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align='end'
            onCloseAutoFocus={(e) => {
              if (
                supportOpen ||
                avatarOpen ||
                deleteOpen ||
                resizeOpen ||
                archiveOpen ||
                cancelArchiveOpen
              )
                e.preventDefault()
            }}
          >
            {/* View backups and Update OpenClaw are off the menu for now
                (Samuel, 24 Nov 2026); their routes stay. */}
            {managed && (
              <DropdownMenuItem onSelect={() => setAvatarOpen(true)}>
                <Smile /> Change avatar
              </DropdownMenuItem>
            )}
            <DropdownMenuItem onSelect={() => setSupportOpen(true)}>
              <LifeBuoy /> Contact support
            </DropdownMenuItem>
            {canResize && (
              <DropdownMenuItem onSelect={() => setResizeOpen(true)}>
                <Maximize2 /> Resize box
              </DropdownMenuItem>
            )}
            {archiveAction && (
              <DropdownMenuItem onSelect={() => setArchiveOpen(true)}>
                {unarchive ? <ArchiveRestore /> : <Archive />}
                {unarchive ? 'Unarchive agent' : 'Archive agent'}
              </DropdownMenuItem>
            )}
            {owner &&
              (claw.archive === 'archiving' ||
                claw.archive === 'archive-blocked' ||
                claw.archive === 'archive-cancel-blocked') && (
                <DropdownMenuItem onSelect={() => setCancelArchiveOpen(true)}>
                  Cancel archive
                </DropdownMenuItem>
              )}
            {canDelete && (
              <DropdownMenuItem
                variant='destructive'
                onSelect={() => setDeleteOpen(true)}
              >
                <Trash2 /> Delete box
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </Corner>
      {managed && (
        <MascotPicker
          claw={claw}
          open={avatarOpen}
          onOpenChange={setAvatarOpen}
          onCloseAutoFocus={backToMenu}
        />
      )}
      <ContactSupport
        agent={claw}
        open={supportOpen}
        onOpenChange={setSupportOpen}
        onCloseAutoFocus={backToMenu}
      />
      {canResize && (
        <ResizeBox
          claw={claw}
          sizes={sizes}
          open={resizeOpen}
          onOpenChange={setResizeOpen}
          onCloseAutoFocus={backToMenu}
        />
      )}
      {archiveOpen && (
        <ArchiveBox
          claw={claw}
          open={archiveOpen}
          onOpenChange={setArchiveOpen}
          onCloseAutoFocus={backToMenu}
        />
      )}
      {cancelArchiveOpen && (
        <ArchiveBox
          claw={claw}
          cancelling
          open={cancelArchiveOpen}
          onOpenChange={setCancelArchiveOpen}
          onCloseAutoFocus={backToMenu}
        />
      )}
      {owner && (
        <DeleteBox
          claw={claw}
          open={deleteOpen}
          onOpenChange={setDeleteOpen}
          onCloseAutoFocus={backToMenu}
        />
      )}
    </>
  )
}
