# Design

- Base: shadcn/ui components as shipped by shadcn-admin. Prefer a stock
  component over a custom one.
- Theme: Arc Forge tokens in `src/styles/theme.css` (dark first, red accent
  `#e5243b`, Geist and JetBrains Mono). The tokens will move to the shared
  `arcforgelabs/themes` engine when it is ready.
- People see "Agents" (the OpenClaw word). Code, routes and data keep `claw`.
- Agents show as cards or a list (the person picks; the choice stays on the
  device): label, host in mono, status, version, Open.
- Shell, as the OpenClaw Enterprise console: one account menu at the bottom
  of the sidebar, one sidebar button in the top bar, no top-bar avatar.
- Lists: search first, then the main action at the end of the same row. A
  table with a header row when the items share columns (Team, Support).
- Red (`--primary`) marks the one main action on a page. Other buttons are
  outlined. Charts and status use neutral colours.
- Touch screens: controls are at least 44 by 44 pixels. Content stays clear
  of a notch (`viewport-fit=cover`, safe-area padding), as in the OpenClaw
  Control UI.
- Check every page at desktop and phone width (390px) in light and dark.
  No sideways scroll.
