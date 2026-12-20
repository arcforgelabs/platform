const windowsVersion = '2026.12.16-arcforge.2'
const releases = 'https://github.com/arcforgelabs/openclaw/releases'
const windowsTag = `desktop-v${windowsVersion}`

export const DOWNLOADS = {
  mac: {
    label: 'macOS',
    file: 'OpenClaw for Mac',
    href: 'https://github.com/openclaw/openclaw/releases/latest',
  },
  windows: {
    label: 'Windows',
    file: 'Arc Forge OpenClaw for Windows x64',
    href: `${releases}/download/${windowsTag}/arc-forge-openclaw-windows_${windowsVersion}_x64.zip`,
    installGuide: `${releases}/tag/${windowsTag}`,
  },
  windowsNode: {
    label: 'Windows Companion',
    file: 'OpenClaw Companion',
    href: 'https://github.com/openclaw/openclaw-windows-node/releases/latest/download/OpenClawCompanion-Setup-x64.exe',
  },
  linux: {
    label: 'Linux',
    file: 'OpenClaw AppImage or .deb',
    href: 'https://github.com/openclaw/openclaw/releases/latest',
  },
} as const

const arcForgeDesktopVersion = '2026.12.4-arcforge.5'
const arcForgeDesktopTag = `desktop-v${arcForgeDesktopVersion}`
const arcForgeDesktopRelease = `${releases}/download/${arcForgeDesktopTag}`

export const ARCFORGE_LINUX_DESKTOP = {
  installGuide: `${releases}/tag/${arcForgeDesktopTag}`,
  linux: `${arcForgeDesktopRelease}/arc-forge-openclaw-linux-native_${arcForgeDesktopVersion}_amd64.deb`,
} as const

// Connect a computer passes Cloudflare Access with the person's WARP sign-in
// (tofu/keycloak warp.tf): the desktop apps have no Access sign-in of their own.
export const WARP = {
  href: 'https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/download/',
  team: 'arcforgelabs',
} as const
