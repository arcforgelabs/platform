import { useSyncExternalStore } from 'react'
import shellColors from '../../vendor/openclaw-lobsterdex/shell-colors.json'
import type { Claw } from './api'
import { useAvatarAccent } from './avatar-accent'

// The image and its backdrop share the same validated upstream palette.
export function agentPalette(claw: Claw) {
  const requested = claw.appearance?.palette ?? 'crimson'
  const id = Object.prototype.hasOwnProperty.call(shellColors, requested)
    ? requested
    : 'crimson'
  return { id, shell: shellColors[id as keyof typeof shellColors] }
}

// Compare the original shell with each theme's card before tinting effects.
// Keep the SVG untouched, including its highlights and facial details.
export function portraitColors(shell: string) {
  if (!/^#[0-9a-f]{6}$/i.test(shell)) return { shell, matte: 'transparent' }
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(shell.slice(i, i + 2), 16) / 255
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b
  const dark = (y + 0.05) / 0.06 < 3
  const light = 1.05 / (y + 0.05) < 3
  const tint = (color: string) =>
    'color-mix(in srgb, ' + shell + ' 35%, ' + color + ')'
  const day = light ? tint('black') : shell
  const night = dark ? tint('white') : shell
  return {
    shell: day === night ? shell : 'light-dark(' + day + ', ' + night + ')',
    matte:
      'light-dark(' +
      (light ? day : 'transparent') +
      ', ' +
      (dark ? night : 'transparent') +
      ')',
  }
}

export const illustrations = Object.keys(shellColors).filter(
  (id) => id !== 'ascii' && id !== 'pixel'
)
function isAvatarImage(value: string) {
  return (
    value.length <= 16000 &&
    /^data:image\/(webp|png|jpeg);base64,[a-zA-Z0-9+/]+=*$/.test(value)
  )
}
const changed = 'console-illustration'
function subscribe(callback: () => void) {
  window.addEventListener(changed, callback)
  window.addEventListener('storage', callback)
  return () => {
    window.removeEventListener(changed, callback)
    window.removeEventListener('storage', callback)
  }
}
// A device preference. Never submit illustration names to the pixel mascot API.
export function useIllustration(claw: Claw) {
  const key = JSON.stringify(['lobsterdex', claw.account ?? null, claw.name])
  const local = useSyncExternalStore(
    subscribe,
    () => {
      try {
        return localStorage.getItem(key)
      } catch {
        return null
      }
    },
    () => null
  )
  const stored = claw.appearance?.syncAvatar
    ? claw.appearance.illustration
    : local
  const image =
    !claw.appearance?.syncAvatar && local && isAvatarImage(local)
      ? local
      : undefined
  const fallback = agentPalette(claw).id
  const id =
    stored && illustrations.includes(stored)
      ? stored
      : illustrations.includes(fallback)
        ? fallback
        : 'crimson'
  const saved = !!image || (!!stored && illustrations.includes(stored))
  const avatar = image ?? (!saved ? claw.appearance?.avatar : undefined)
  const accent = useAvatarAccent(
    avatar && isAvatarImage(avatar) ? avatar : undefined
  )
  const artId = avatar?.match(/^\/lobsterdex\/([a-z0-9_-]+)\.svg$/i)?.[1] ?? id
  const color =
    shellColors[artId as keyof typeof shellColors] ?? shellColors.crimson
  return {
    id,
    image: avatar,
    saved,
    ...portraitColors(accent ?? (artId === 'mood' ? '#7f77dd' : color)),
    choose(next: string) {
      if (!illustrations.includes(next) && !isAvatarImage(next)) return false
      try {
        localStorage.setItem(key, next)
        window.dispatchEvent(new Event(changed))
        return true
      } catch {
        return false
      }
    },
  }
}
