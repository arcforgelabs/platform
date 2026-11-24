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

export function thisSystem(agent = navigator.userAgent): System {
  if (/Windows/i.test(agent)) return 'windows'
  if (/Mac OS X|Macintosh/i.test(agent)) return 'mac'
  return 'linux'
}
