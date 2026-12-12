import {
  type ReactElement,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from 'react'
import {
  Check,
  CircleAlert,
  CircleHelp,
  CircleMinus,
  CirclePause,
  Cloud,
  Link2,
  Monitor,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'

function CardTooltip({
  children,
  content,
  className,
  toggleOnClick = false,
}: {
  children: ReactElement
  content: ReactNode
  className?: string
  toggleOnClick?: boolean
}) {
  const [open, setOpen] = useState(false)
  const openBeforePress = useRef<boolean | undefined>(undefined)
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger
        asChild
        onPointerDown={(event) => {
          const touch = event.pointerType === 'touch'
          openBeforePress.current = touch || toggleOnClick ? open : undefined
          // Let the tap toggle the tooltip instead of dismissing it on press.
          if (touch) event.preventDefault()
        }}
        onClick={(event) => {
          const wasOpen =
            event.detail === 0 && toggleOnClick ? open : openBeforePress.current
          openBeforePress.current = undefined
          if (wasOpen === undefined) return
          event.preventDefault()
          setOpen(!wasOpen)
        }}
      >
        {children}
      </TooltipTrigger>
      <TooltipContent className={className}>{content}</TooltipContent>
    </Tooltip>
  )
}

export function MetadataIcon({
  label,
  detail,
  className,
  children,
}: {
  label: string
  detail?: string
  className?: string
  children: ReactNode
}) {
  return (
    <CardTooltip
      toggleOnClick
      content={
        <>
          {label}
          {detail && (
            <div className='mt-0.5 text-muted-foreground'>{detail}</div>
          )}
        </>
      }
    >
      <Button
        type='button'
        variant='ghost'
        size='icon'
        aria-label={detail ? `${label}. ${detail}` : label}
        className={cn(
          'size-8 cursor-help text-muted-foreground any-pointer-coarse:size-11',
          className
        )}
      >
        {children}
      </Button>
    </CardTooltip>
  )
}

export function AgentKind({ local = false }: { local?: boolean }) {
  const Icon = local ? Monitor : Cloud
  return (
    <MetadataIcon label={local ? 'Local agent' : 'Cloud agent'}>
      <Icon aria-hidden />
    </MetadataIcon>
  )
}

const statusSymbols = {
  down: CircleMinus,
  paused: CirclePause,
  unknown: CircleHelp,
}

export function AgentStatus({
  label,
  detail,
  state,
}: {
  label: string
  detail?: string
  state: 'ok' | 'off' | keyof typeof statusSymbols
}) {
  if (state === 'ok' || state === 'off') {
    return (
      <MetadataIcon label={label} detail={detail}>
        <span
          aria-hidden
          className={cn(
            'size-2 rounded-full',
            state === 'ok' ? 'bg-ok' : 'border border-muted-foreground'
          )}
        />
      </MetadataIcon>
    )
  }
  const Icon = statusSymbols[state]
  return (
    <MetadataIcon
      label={label}
      detail={detail}
      className={state === 'down' ? 'text-destructive' : 'text-warn'}
    >
      <Icon aria-hidden />
    </MetadataIcon>
  )
}

export function CopyAgentUrl({ url, label }: { url: string; label: string }) {
  const [feedback, setFeedback] = useState<{ copied: boolean }>()
  useEffect(() => {
    if (!feedback) return
    const timeout = window.setTimeout(() => setFeedback(undefined), 1500)
    return () => window.clearTimeout(timeout)
  }, [feedback])

  const Icon = feedback ? (feedback.copied ? Check : CircleAlert) : Link2
  const message = feedback
    ? feedback.copied
      ? 'Link copied'
      : 'Could not copy link'
    : ''

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setFeedback({ copied: true })
    } catch {
      setFeedback({ copied: false })
    }
  }

  return (
    <>
      <CardTooltip
        className='max-w-[min(24rem,calc(100vw-2rem))] text-start wrap-anywhere'
        content={
          <>
            <div>{message || 'Copy link'}</div>
            <div className='mt-0.5 text-muted-foreground'>{url}</div>
          </>
        }
      >
        <Button
          type='button'
          size='icon'
          variant='ghost'
          aria-label={`Copy URL for ${label}`}
          className='size-8 cursor-pointer text-muted-foreground any-pointer-coarse:size-11'
          onClick={copy}
        >
          <Icon
            aria-hidden
            className={cn(
              feedback &&
                'motion-safe:animate-in motion-safe:duration-150 motion-safe:zoom-in-75',
              feedback && (feedback.copied ? 'text-ok' : 'text-destructive')
            )}
          />
        </Button>
      </CardTooltip>
      <span className='sr-only' role='status'>
        {message}
      </span>
    </>
  )
}
