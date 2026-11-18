import { agentPalette } from '@/lib/agent-palette'
import { type Claw } from '@/lib/api'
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
  const palette = agentPalette(claw).id
  return (
    <img
      src={'/lobsterdex/' + palette + '.svg'}
      alt=''
      aria-hidden
      className={className}
    />
  )
}
