import { useIllustration } from '@/lib/agent-palette'
import { type Claw } from '@/lib/api'
import { PixelIcon } from './pixel-icon'

export function AgentAvatar({
  claw,
  className,
}: {
  claw: Claw
  className?: string
}) {
  const palette = useIllustration(claw).id
  if (claw.appearance?.avatar)
    return <img src={claw.appearance.avatar} alt='' className={className} />
  if (claw.appearance?.style === 'pixel')
    return <PixelIcon name={claw.name} className={className} />

  return (
    <img
      src={'/lobsterdex/' + palette + '.svg'}
      alt=''
      aria-hidden
      className={className}
    />
  )
}
