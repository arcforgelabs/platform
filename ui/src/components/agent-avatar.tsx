import { type Claw } from '@/lib/api'
import palettes from '../../vendor/openclaw-lobsterdex/palettes.json'
import { PixelIcon } from './pixel-icon'

export function AgentAvatar({
  claw,
  className,
}: {
  claw: Claw
  className?: string
}) {
  if (claw.appearance?.style === 'pixel')
    return <PixelIcon name={claw.name} className={className} />
  const palette = palettes.includes(claw.appearance?.palette ?? '')
    ? claw.appearance!.palette
    : 'crimson'
  return (
    <img
      src={'/lobsterdex/' + palette + '.svg'}
      alt=''
      aria-hidden
      className={className}
    />
  )
}
