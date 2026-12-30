import { useIllustration } from '@/lib/agent-palette'
import { type Claw } from '@/lib/api'
import { cn } from '@/lib/utils'
import { PixelIcon } from './pixel-icon'

export function AgentAvatar({
  claw,
  className,
}: {
  claw: Claw
  className?: string
}) {
  const palette = useIllustration(claw)
  if (palette.image)
    return (
      <img
        alt=''
        src={palette.image}
        style={
          palette.image.startsWith('/lobsterdex/')
            ? { backgroundColor: palette.matte }
            : undefined
        }
        className={cn(
          className,
          'rounded-full',
          !palette.image.startsWith('/lobsterdex/') &&
            'object-cover object-center p-0 outline-1 -outline-offset-1 outline-foreground/30'
        )}
      />
    )
  if (claw.appearance?.style === 'pixel')
    return <PixelIcon name={claw.name} className={className} />

  return (
    <img
      src={'/lobsterdex/' + palette.id + '.svg'}
      alt=''
      aria-hidden
      style={{ backgroundColor: palette.matte }}
      className={cn(className, 'rounded-full')}
    />
  )
}
