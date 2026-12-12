# Design

- Base: shadcn/ui components as shipped by shadcn-admin. Prefer a stock
  component over a custom one.
- Theme: the OpenClaw Control UI theme engine, copied from upstream. Tokens
  and families in `src/styles/openclaw/base.css`, one palette per family in
  `public/themes/`, faces in `public/fonts/`, logic in `src/lib/theme.ts`,
  first paint in `public/theme-boot.js`. `src/styles/theme.css` only maps the
  upstream tokens onto the shadcn names; it holds no colour. Default: Knot
  (crimson on true black, Geist), the Arc Forge look, in dark. People can pick
  any of the 11 upstream families and System, Light or Dark. To update, copy
  the upstream files again; do not edit them here.
- Corners follow the upstream `--radius-*` chain (10px controls, 14px and
  20px surfaces), so a family such as CRT can square them.
- People see "Agents" (the OpenClaw word). Code, routes and data keep `claw`.
- Agents show as cards or a list (the person picks; the choice stays on the
  device). Compact controls show current status, agent type, the link, and
  backup status where available. Tooltips appear on hover, focus, or tap.
  On touch screens, tap the visible link control again to copy the URL.
- Shell, as the OpenClaw Enterprise console: one account menu at the bottom
  of the sidebar, no top-bar avatar.
- Sidebar head, as the Blacksmith console (study of 17 November 2026): the
  Arc Forge word mark (the logo mark as the A and F, then RC and ORGE in
  Arcforge Petch Bold, as on the arcforge.au link preview), with the
  collapse button at its right. The word mark is outlines, cut from the link
  preview artwork: no font, no background. Desktop has no top bar. The closed
  sidebar is an icon rail that shows only the AF, at the same size and in the
  same place as in the open word mark; a click on it opens the sidebar again.
- Tooltips, as the Blacksmith console: a small neutral label, 4px from its
  trigger, no arrow, no delay.
- Geist Pixel (Square) is a display face: only headline numbers, such as
  the Usage total. Never body text.
- Lists: search first, then the main action at the end of the same row. A
  table with a header row when the items share columns (Team, Support).
- Red (`--primary`) marks the one main action on a page. Other buttons are
  outlined. Charts and status use neutral colours.
- Phones, as the OpenClaw Control UI: a floating header with a round menu
  button, the page title in the centre and a round pill for the page's main
  action (icon only). The drawer slides in from the left, round on its open
  side. A 12px gutter.
- Touch screens: controls are at least 44 by 44 pixels. Content stays clear
  of a notch (`viewport-fit=cover`, safe-area padding), as in the OpenClaw
  Control UI.
- Check every page at desktop and phone width (390px) in light and dark.
  No sideways scroll.
