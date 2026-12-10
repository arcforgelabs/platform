// The stock OpenClaw app for each system, from the OpenClaw release pages
// (worker/routes/devices.ts, Connect a computer).

export const DOWNLOADS = {
  mac: {
    label: 'macOS',
    file: 'OpenClaw for Mac',
    href: 'https://github.com/openclaw/openclaw/releases/latest',
  },
  windows: {
    label: 'Windows',
    file: 'OpenClaw Companion',
    href: 'https://github.com/openclaw/openclaw-windows-node/releases/latest/download/OpenClawCompanion-Setup-x64.exe',
  },
  linux: {
    label: 'Linux',
    file: 'OpenClaw AppImage or .deb',
    href: 'https://github.com/openclaw/openclaw/releases/latest',
  },
} as const
export type System = keyof typeof DOWNLOADS

export const ARCFORGE_LINUX_DESKTOP_RELEASES =
  'https://github.com/arcforgelabs/openclaw/releases'

export function thisSystem(agent = navigator.userAgent): System {
  if (/Windows/i.test(agent)) return 'windows'
  if (/Mac OS X|Macintosh/i.test(agent)) return 'mac'
  return 'linux'
}

// Connect a computer passes Cloudflare Access with the person's WARP sign-in
// (tofu/keycloak warp.tf): the desktop apps have no Access sign-in of their own.
export const WARP = {
  href: 'https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/download/',
  team: 'arcforgelabs',
} as const
