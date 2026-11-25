import { useRef, useState } from 'react'
import { Ellipsis, LifeBuoy, Shield, Smile } from 'lucide-react'
import { agentPalette } from '@/lib/agent-palette'
import {
  type AgentPicture,
  useAgentPicture,
  useBlobMotion,
} from '@/lib/agent-picture'
import { lineColor } from '@/lib/agent-status'
import { type Check, CHECKS_MAX, type Claw } from '@/lib/api'
import { useBackups } from '@/lib/console-api'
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
import { MascotPicker } from './mascot-picker'
import { SupportAccess } from './support-access'
import { TicketAccess } from './ticket-access'

// The status line under the picture (Samuel, 24 Nov 2026): a timeline of the
// box's latest checks in a fixed number of marks, newest on the right. Green
// is online, yellow is "could not tell", red is offline. Marks with no check
// yet are grey, so every card always shows the same count. Each new check
// takes the right-hand mark and the older ones step left. An agent with no
// checks yet shows its single status, if any.
function StatusStrip({ claw, row }: { claw: Claw; row: boolean }) {
  const checks: Check[] =
    claw.checks && claw.checks.length > 0
      ? claw.checks.slice(-CHECKS_MAX)
      : claw.status
        ? [{ at: '', state: claw.status === 'online' ? 'ok' : 'down' }]
        : []
  if (checks.length === 0) return null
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
            className={cn(
              'min-w-0 flex-1',
              c ? lineColor[c.state] : 'bg-muted-foreground/25',
              newest && c && 'animate-[check-in_450ms_steps(3)]'
            )}
          />
        )
      })}
    </div>
  )
}

// The last backup of this agent, as "2 h", or undefined.
function useLastBackup(name: string) {
  const { data } = useBackups()
  const times = data
    ?.find((b) => b.claw === name)
    ?.points.map((p) => p.at)
    .sort()
  const last = times?.[times.length - 1]
  return last ? ago(last) : undefined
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
}: {
  claw: Claw
  // feature: the poster with a taller picture, for the main agent on Home.
  layout?: 'poster' | 'row' | 'feature'
}) {
  const row = layout === 'row'
  const last = useLastBackup(claw.name)
  const picture = useAgentPicture()
  const [hover, setHover] = useState(false)
  const pointer = useRef<Pointer>({ x: 0.5, y: 0.5, at: 0, inside: false })
  return (
    <Card
      onPointerEnter={() => {
        pointer.current.inside = true
        setHover(true)
      }}
      onPointerLeave={() => {
        pointer.current.inside = false
        setHover(false)
      }}
      // On the Card, not the picture: the card-wide link lies on top of the
      // picture and takes its pointer events, so a handler there never ran
      // (Samuel, 24 Nov 2026: the mascot did not follow the pointer).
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
      {/* The whole card opens the agent (Samuel, 24 Nov 2026: no Open
          button). The link covers the card; the more menu sits above it. */}
      <a
        href={claw.url}
        target='_blank'
        rel='noopener noreferrer'
        aria-label={`Open ${claw.label}`}
        className='absolute inset-0 z-[1] rounded-[inherit] outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
      />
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
            <ClawActions claw={claw} split />
          </div>
        )}
      </CardPicture>
      <StatusStrip claw={claw} row={row} />
      <div
        className={
          row
            ? 'flex min-w-0 flex-1 flex-wrap items-center gap-x-6 gap-y-3 p-4'
            : 'p-5'
        }
      >
        <div className={cn('min-w-0', row && 'flex-1')}>
          <div className='flex flex-wrap items-center gap-3'>
            {/* The outline OpenClaw mark until each box reports the profile
                picture set in OpenClaw (Samuel, 24 Nov 2026). */}
            <span
              aria-hidden
              className='flex size-8 shrink-0 items-center justify-center rounded-full border bg-muted/40 text-muted-foreground'
            >
              <OpenClawMark outline className='size-4' />
            </span>
            <h3
              className={cn(
                'truncate leading-tight font-normal text-strong',
                row ? 'text-lg' : 'text-xl'
              )}
            >
              {claw.label}
            </h3>
            {row && <ClawStatus claw={claw} />}
          </div>
          <p className='mt-1 truncate font-mono text-xs text-muted-foreground'>
            {new URL(claw.url).host}
            {claw.version && ` · v${claw.version}`}
          </p>
          <p className='mt-1 text-xs text-muted-foreground'>
            {last ? `Last backup ${last} ago` : 'No backup yet'}
          </p>
        </div>
        <div
          className={cn(
            'flex max-w-full flex-wrap items-center gap-2',
            row ? 'w-full sm:w-auto' : 'mt-4'
          )}
        >
          {row ? <ClawActions claw={claw} /> : <ClawStatus claw={claw} />}
        </div>
      </div>
    </Card>
  )
}

// A small tag, as Blacksmith's "Peak" and "Coming soon" tags.
export function ClawStatus({ claw }: { claw: Claw }) {
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <span
      className='flex shrink-0 items-center gap-1.5 rounded-md border bg-background/80 px-2 py-0.5 text-xs text-strong capitalize backdrop-blur-sm'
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

// The three-dot menu holds management tools. The card itself opens the agent.
export function ClawActions({
  claw,
  split = false,
}: {
  claw: Claw
  // On the poster card: the menu sits in the picture's top corner.
  split?: boolean
}) {
  const { managed } = useUpdateState(claw.name)
  const [supportOpen, setSupportOpen] = useState(false)
  const [mascotOpen, setMascotOpen] = useState(false)
  const [ticketsOpen, setTicketsOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  return (
    <>
      {managed && (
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
                  if (supportOpen || mascotOpen || ticketsOpen)
                    e.preventDefault()
                }}
              >
                {/* View backups and Update OpenClaw are off the menu for now
                    (Samuel, 24 Nov 2026); their routes stay. */}
                <DropdownMenuItem onSelect={() => setMascotOpen(true)}>
                  <Smile /> Change mascot
                </DropdownMenuItem>
                <DropdownMenuItem onSelect={() => setSupportOpen(true)}>
                  <Shield /> Support access
                </DropdownMenuItem>
                <DropdownMenuItem onSelect={() => setTicketsOpen(true)}>
                  <LifeBuoy /> Ticket access
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </Corner>
          <MascotPicker
            claw={claw}
            open={mascotOpen}
            onOpenChange={setMascotOpen}
            onCloseAutoFocus={(e) => {
              e.preventDefault()
              menuButton.current?.focus()
            }}
          />
          <TicketAccess
            box={claw.name}
            label={claw.label}
            open={ticketsOpen}
            onOpenChange={setTicketsOpen}
            onCloseAutoFocus={(e) => {
              e.preventDefault()
              menuButton.current?.focus()
            }}
          />
          <SupportAccess
            box={claw.name}
            label={claw.label}
            open={supportOpen}
            onOpenChange={setSupportOpen}
            onCloseAutoFocus={(e) => {
              e.preventDefault()
              menuButton.current?.focus()
            }}
          />
        </>
      )}
    </>
  )
}
