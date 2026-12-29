import { type RefObject, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import {
  Archive,
  ArchiveRestore,
  CircleAlert,
  CircleHelp,
  DatabaseBackup,
  Ellipsis,
  LifeBuoy,
  LoaderCircle,
  Maximize2,
  Pencil,
  Smile,
  Star,
  Trash2,
  Undo2,
} from 'lucide-react'
import { toast } from 'sonner'
import { useIllustration } from '@/lib/agent-palette'
import { type AgentPicture, useBlobMotion } from '@/lib/agent-picture'
import { agentNotice, lastState } from '@/lib/agent-status'
import { type Claw, demo, useMe, sendJson } from '@/lib/api'
import {
  type ClawBackups,
  useBackups,
  useBoxRemoval,
  useBoxResizes,
} from '@/lib/console-api'
import { since } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Dialog, DialogTrigger } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { AgentNoticeContent } from '@/components/agent-notice'
import { AsciiArt } from '@/components/ascii-art'
import { mascotOf } from '@/components/mascots'
import { OpenClawMark } from '@/components/openclaw-mark'
import { PixelRain, type Pointer } from '@/components/pixel-rain'
import {
  AgentKind,
  AgentStatus,
  CopyAgentUrl,
  MetadataIcon,
} from './agent-card-metadata'
import { archiveLabel } from './agent-labels'
import { AgentNameInput } from './agent-name'
import { ArchiveBox } from './archive-box'
import { DeleteBox } from './delete-box'
import { LobsterPortrait } from './lobster-portrait'
import { MascotPicker } from './mascot-picker'
import { ResizeBox } from './resize-box'
import { useRename } from './use-agent-rename'

export function BackupStatus({
  backup,
  pending,
}: {
  backup?: ClawBackups
  pending: boolean
}) {
  const last = backup?.points.reduce(
    (latest, point) => (point.at > latest ? point.at : latest),
    ''
  )
  const lastBackup = last ? `Last backup ${since(last)}` : undefined
  const label = pending
    ? 'Loading backup status'
    : !backup || backup.state === 'unknown'
      ? 'Backup status unavailable'
      : backup.state === 'off'
        ? 'Scheduled backups off'
        : (lastBackup ?? 'No backup yet')
  return (
    <MetadataIcon
      label={label}
      detail={backup?.state === 'off' ? lastBackup : undefined}
      className={cn(backup?.state === 'on' && (last ? 'text-ok' : 'text-warn'))}
    >
      <DatabaseBackup aria-hidden />
    </MetadataIcon>
  )
}

// Keep each agent’s assigned artwork when the global picture chooser is absent.
function CardPicture({
  illustration,
  claw,
  picture,
  row,
  tall = false,
  hover,
  pointer,
  children,
}: {
  illustration: ReturnType<typeof useIllustration>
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
      className={cn(
        'agent-artwork relative flex items-center justify-center overflow-hidden',
        lobster
          ? 'artwork-illustrated'
          : picture === 'pixel'
            ? 'text-primary'
            : 'artwork-ascii text-primary/70',
        row
          ? 'min-h-28 w-20 shrink-0 self-stretch min-[480px]:w-28 sm:min-h-32 sm:w-40'
          : tall
            ? 'h-56'
            : 'h-36'
      )}
    >
      {lobster && claw.appearance?.avatar && !illustration.saved ? (
        <img
          alt=''
          className={cn(
            'object-contain transition-transform motion-safe:group-hover/card:scale-110',
            row ? 'size-12' : 'size-24'
          )}
          src={claw.appearance.avatar}
        />
      ) : lobster ? (
        <LobsterPortrait palette={illustration.id} small={row} />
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

// Keep the rain behind a solid surface, even while the icon changes colour.
export const artworkControl =
  'artwork-control rounded-full bg-card dark:bg-card transition-colors hover:bg-card dark:hover:bg-card hover:border-primary/60 hover:text-primary focus-visible:border-primary/60 focus-visible:text-primary data-[state=open]:border-primary/60 data-[state=open]:text-primary motion-reduce:transition-none'

// Only hide controls when the pointer can reveal them. Keep keyboard and menu access.
const revealOnCard =
  'opacity-0 group-hover/card:opacity-100 group-has-[:focus-visible]/card:opacity-100 group-has-[[data-state=open]]/card:opacity-100 [@media(hover:none)]:opacity-100 [@media(any-pointer:coarse)]:opacity-100'

export function ClawCard({
  claw,
  layout = 'poster',
  details = false,
}: {
  claw: Claw
  details?: boolean
  // feature: the poster with a taller picture, for the main agent on Home.
  layout?: 'poster' | 'row' | 'feature'
}) {
  const row = layout === 'row'
  const { data: me } = useMe()
  const readOnly = claw.connection && claw.connection !== 'connected'
  const canRename =
    demo ||
    me?.accounts?.some(
      (account) =>
        account.id === claw.account &&
        (account.role === 'owner' || account.role === 'admin')
    ) === true
  const { data: backups, isPending: backupsPending } = useBackups()
  // The backups list includes only agents this owner or admin can manage.
  const backup = backups?.find((item) => item.claw === claw.name)
  const rename = useRename(claw)
  const [editingName, setEditingName] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  const actions = (
    <ClawActions
      claw={claw}
      split={!row}
      managed={claw.appearance?.syncAvatar ? canRename : Boolean(backup)}
      menuButton={menuButton}
      renamePending={Boolean(readOnly) || rename.isPending || editingName}
      onRename={canRename ? () => setEditingName(true) : undefined}
    />
  )
  const nameSize = row ? 'text-base font-medium' : 'text-xl'
  return (
    <AgentCardFrame
      claw={claw}
      layout={layout}
      details={details}
      canOpen={!claw.archive || claw.archive === 'available'}
      actions={actions}
      editor={
        editingName &&
        !readOnly && (
          <AgentNameInput
            claw={claw}
            className={nameSize}
            onFinish={(label, restoreFocus) => {
              setEditingName(false)
              if (
                label !== undefined &&
                (label.trim() !== claw.label || claw.nameUpdate)
              )
                rename.mutate(label)
              if (restoreFocus) menuButton.current?.focus()
            }}
          />
        )
      }
      metadata={
        <>
          {' '}
          {details && claw.archive && claw.archive !== 'available' && (
            <StatusIcon claw={claw} />
          )}
          {!details && (
            <>
              <StatusIcon claw={claw} />
              <AgentKind />
              <CopyAgentUrl key={claw.url} url={claw.url} label={claw.label} />
              <BackupStatus backup={backup} pending={backupsPending} />
            </>
          )}
        </>
      }
    />
  )
}

export function AgentCardFrame({
  claw,
  layout,
  details,
  canOpen,
  actions,
  editor,
  metadata,
}: {
  claw: Claw
  layout: 'poster' | 'row' | 'feature'
  details: boolean
  canOpen: boolean
  actions: React.ReactNode
  editor?: React.ReactNode
  metadata?: React.ReactNode
}) {
  const row = layout === 'row'
  const nameSize = row ? 'text-base font-medium' : 'text-xl'
  const picture: AgentPicture =
    claw.appearance?.style === 'pixel' ? 'pixel' : 'lobsterdex'
  const illustration = useIllustration(claw)
  const openLink = useRef<HTMLAnchorElement>(null)
  const [nearOpen, setNearOpen] = useState(false)
  const [hover, setHover] = useState(false)
  const pointer = useRef<Pointer>({ x: 0.5, y: 0.5, at: 0, inside: false })
  const openButton = canOpen && (
    <a
      ref={openLink}
      data-near={nearOpen}
      href={claw.url}
      target='_blank'
      rel='noopener noreferrer'
      aria-label={`Open ${claw.label}`}
      className={cn(
        buttonVariants({ variant: 'outline', size: 'icon' }),
        artworkControl,
        'group/open w-auto gap-0 px-[9px] duration-200',
        row || details
          ? 'row-open'
          : [revealOnCard, 'absolute start-4 bottom-4 z-[2]']
      )}
    >
      <OpenClawMark outline className='size-4 shrink-0' />
      <span
        aria-hidden
        className='max-w-0 overflow-hidden text-sm font-medium whitespace-nowrap opacity-0 transition-all duration-200 group-focus-visible/open:ms-1.5 group-focus-visible/open:me-1 group-focus-visible/open:max-w-16 group-focus-visible/open:opacity-100 group-data-[near=true]/open:ms-1.5 group-data-[near=true]/open:me-1 group-data-[near=true]/open:max-w-16 group-data-[near=true]/open:opacity-100 motion-reduce:transition-none [@media(any-pointer:coarse)]:ms-1.5 [@media(any-pointer:coarse)]:me-1 [@media(any-pointer:coarse)]:max-w-16 [@media(any-pointer:coarse)]:opacity-100'
      >
        Open
      </span>
    </a>
  )
  return (
    <Card
      style={
        picture === 'lobsterdex'
          ? ({
              '--artwork-shell':
                illustration.id === 'mood' ? '#7f77dd' : illustration.shell,
            } as React.CSSProperties)
          : undefined
      }
      onPointerEnter={() => {
        pointer.current.inside = true
        setHover(true)
      }}
      onPointerCancel={() => setNearOpen(false)}
      onPointerLeave={() => {
        setNearOpen(false)
        pointer.current.inside = false
        setHover(false)
      }}
      // On the Card, so the mascot follows the pointer anywhere on the card
      // (24 Nov 2026).
      onPointerMove={(e) => {
        const link = openLink.current
        if (link && e.pointerType === 'mouse') {
          // Anchor to the icon, not the expanding edge, to avoid flicker.
          // Portalled menus can bubble pointer events from outside this card.
          const mark = link.querySelector('svg')?.getBoundingClientRect()
          if (mark) {
            const dx = e.clientX - (mark.left + mark.width / 2)
            const dy = e.clientY - (mark.top + mark.height / 2)
            setNearOpen(
              e.currentTarget.contains(e.target as Node) &&
                (link.contains(e.target as Node) ||
                  dx * dx + dy * dy <= 136 * 136)
            )
          }
        }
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
        row && 'flex-row',
        row &&
          'items-center gap-3 p-3 [&_.agent-artwork]:size-16 [&_.agent-artwork]:min-h-0 [&_.agent-artwork]:self-center [&_.agent-artwork]:rounded-xl'
      )}
    >
      <CardPicture
        illustration={illustration}
        claw={claw}
        picture={picture}
        row={row}
        tall={layout === 'feature'}
        hover={hover}
        pointer={pointer}
      >
        {!row && !details && openButton}
        {/* The more menu at the top right. */}
        {!row && (
          <div className='pointer-events-none absolute inset-0 [&>span]:pointer-events-auto'>
            {actions}
          </div>
        )}
      </CardPicture>
      <div
        className={
          row
            ? 'flex min-w-0 flex-1 flex-wrap items-center justify-between gap-1'
            : 'flex flex-1 flex-col p-5'
        }
      >
        <div className={cn('min-w-0', row ? 'flex-1 basis-20' : 'flex-1')}>
          <div className='flex w-full min-w-0 items-center gap-3'>
            {editor || (
              <h3
                className={cn(
                  'min-w-0 truncate leading-tight font-normal text-strong',
                  nameSize
                )}
              >
                {claw.label}
              </h3>
            )}
            {claw.primary && !editor && (
              <Star
                role='img'
                aria-label={claw.label + ' is your primary agent'}
                className='size-3.5 shrink-0 fill-primary text-primary'
              />
            )}
          </div>
          {claw.nameUpdate?.state === 'pending' && (
            <p
              className='mt-1 flex items-center gap-1.5 text-xs text-muted-foreground'
              role='status'
            >
              <LoaderCircle
                aria-hidden
                className='size-3 shrink-0 motion-safe:animate-spin'
              />
              <span className='truncate'>
                Saving “{claw.nameUpdate.target}”
              </span>
            </p>
          )}
        </div>
        <div
          className={cn(
            'flex max-w-full flex-wrap items-center gap-1',
            row ? 'gap-0 sm:gap-1' : 'mt-3'
          )}
        >
          {metadata}
          {(row || details) && openButton}
          {row && actions}
        </div>
      </div>
    </Card>
  )
}

const healthLabel = {
  ok: 'Online',
  unknown: 'Status unknown',
  down: 'Offline',
  off: 'Off',
} as const

export function StatusIcon({ claw }: { claw: Claw }) {
  const detail = claw.version ? `Version ${claw.version}` : undefined
  const archive = claw.archive
  if (archive && archive !== 'available') {
    const blocked = archive.endsWith('-blocked')
    const Icon = blocked
      ? CircleAlert
      : archive === 'archived'
        ? Archive
        : LoaderCircle
    return (
      <MetadataIcon
        label={archiveLabel[archive]}
        detail={detail}
        className={
          blocked
            ? 'text-destructive'
            : archive === 'archived'
              ? undefined
              : 'text-warn'
        }
      >
        <Icon
          aria-hidden
          className={
            Icon === LoaderCircle ? 'motion-safe:animate-spin' : undefined
          }
        />
      </MetadataIcon>
    )
  }
  const state =
    claw.status === 'online'
      ? 'ok'
      : claw.status === 'offline'
        ? 'down'
        : lastState(claw)
  const notice = agentNotice(claw)
  if (notice) {
    const Icon = notice === 'Awaiting report' ? CircleHelp : CircleAlert
    return (
      <Dialog>
        <DialogTrigger asChild>
          <Button
            variant='ghost'
            size='icon'
            className={cn(
              'size-8 any-pointer-coarse:size-11',
              state === 'down' ? 'text-destructive' : 'text-warn'
            )}
            aria-label={`Open notification for ${claw.label}: ${notice}`}
            title={notice}
          >
            <Icon aria-hidden />
          </Button>
        </DialogTrigger>
        <AgentNoticeContent agent={claw} />
      </Dialog>
    )
  }
  return (
    <AgentStatus label={healthLabel[state]} detail={detail} state={state} />
  )
}

// A small tag for Home, as Blacksmith's "Peak" and "Coming soon" tags.
export function ClawStatus({ claw }: { claw: Claw }) {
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
export function Corner({
  split,
  at,
  children,
}: {
  split: boolean
  at: string
  children: React.ReactNode
}) {
  return split ? (
    <span className={cn('absolute top-4 z-[2]', revealOnCard, at)}>
      {children}
    </span>
  ) : (
    <span className='relative z-[2]'>{children}</span>
  )
}

// Agent actions share the menu in Cards and List. The Open button remains separate.
function ClawActions({
  claw,
  split,
  managed,
  menuButton,
  renamePending,
  onRename,
}: {
  claw: Claw
  split: boolean
  managed: boolean
  menuButton: RefObject<HTMLButtonElement | null>
  renamePending: boolean
  onRename?: () => void
}) {
  const { data: me } = useMe()
  const pinned = claw.primary === true
  const client = useQueryClient()
  const save = useMutation({
    mutationFn: async () => {
      if (!claw.account || pinned) throw Error()
      if (!demo) {
        const saved = await sendJson<{ agent: string }>(
          'PUT',
          '/api/accounts/' + claw.account + '/primary-agent',
          { agent: claw.name }
        )
        if (saved.agent !== claw.name) throw Error()
      }
      await client.cancelQueries({ queryKey: ['claws'] })
      client.setQueryData<Claw[]>(['claws'], (rows) =>
        rows?.map((c) =>
          c.account === claw.account
            ? { ...c, primary: c.name === claw.name }
            : c
        )
      )
    },
    onError: () => toast.error('Could not save your Home preference.'),
    onSuccess: () => toast.success(claw.label + ' is now your primary agent.'),
  })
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
  const navigate = useNavigate()
  const [avatarOpen, setAvatarOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [resizeOpen, setResizeOpen] = useState(false)
  const [archiveOpen, setArchiveOpen] = useState(false)
  const [cancelArchiveOpen, setCancelArchiveOpen] = useState(false)
  const renameSelected = useRef(false)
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
              className={artworkControl}
              aria-label={`More for ${claw.label}`}
            >
              <Ellipsis />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className='w-56 max-w-[calc(100vw-1.5rem)] rounded-xl p-1.5 shadow-xl [&_[role=menuitem]]:min-h-10 [&_[role=menuitem]]:gap-3 [&_[role=menuitem]]:rounded-lg [&_[role=menuitem]]:px-3 [&_[role=menuitem]]:text-sm'
            sideOffset={6}
            collisionPadding={12}
            align='end'
            onCloseAutoFocus={(e) => {
              if (renameSelected.current) {
                renameSelected.current = false
                e.preventDefault()
                const trigger = menuButton.current
                const doc = trigger?.ownerDocument
                // The menu can animate out. Respect focus if the user moved on.
                if (
                  doc &&
                  (doc.activeElement === doc.body ||
                    doc.activeElement === trigger)
                )
                  onRename?.()
                return
              }
              if (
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
                (24 Nov 2026); their routes stay. */}
            {me?.uid && claw.account && active && (
              <>
                <DropdownMenuItem
                  disabled={pinned || save.isPending}
                  onSelect={() => save.mutate()}
                >
                  <Star className={cn(pinned && 'fill-primary text-primary')} />
                  {pinned ? 'Primary agent' : 'Set as primary'}
                </DropdownMenuItem>
                <DropdownMenuSeparator className='mx-2 my-1' />
              </>
            )}
            {onRename && (
              <DropdownMenuItem
                disabled={renamePending}
                onSelect={() => {
                  renameSelected.current = true
                }}
              >
                <Pencil /> Rename
              </DropdownMenuItem>
            )}
            {managed && (
              <DropdownMenuItem onSelect={() => setAvatarOpen(true)}>
                <Smile /> Avatar
              </DropdownMenuItem>
            )}
            <DropdownMenuItem
              onSelect={() =>
                void navigate({
                  to: '/support',
                  search: {
                    account: claw.account ?? undefined,
                    compose: true,
                    agent: claw.name,
                  },
                })
              }
            >
              <LifeBuoy /> Support
            </DropdownMenuItem>
            {canResize && (
              <DropdownMenuItem onSelect={() => setResizeOpen(true)}>
                <Maximize2 /> Resize
              </DropdownMenuItem>
            )}
            {archiveAction && (
              <DropdownMenuItem onSelect={() => setArchiveOpen(true)}>
                {unarchive ? <ArchiveRestore /> : <Archive />}
                {unarchive ? 'Unarchive' : 'Archive'}
              </DropdownMenuItem>
            )}
            {owner &&
              (claw.archive === 'archiving' ||
                claw.archive === 'archive-blocked' ||
                claw.archive === 'archive-cancel-blocked') && (
                <DropdownMenuItem
                  aria-label='Cancel archive'
                  onSelect={() => setCancelArchiveOpen(true)}
                >
                  <Undo2 /> Cancel
                </DropdownMenuItem>
              )}
            {canDelete && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  variant='destructive'
                  onSelect={() => setDeleteOpen(true)}
                >
                  <Trash2 /> Delete
                </DropdownMenuItem>
              </>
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
