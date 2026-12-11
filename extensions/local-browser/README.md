# Linux Desktop Browser

Use the browser tab already open in the Linux OpenClaw desktop app. The plugin
adds one optional tool that can inspect a page, click at a point, or type into
the focused field. A compatible desktop app performs the actions in WebKit.

Use OpenClaw Gateway 2026.12.4 or newer. Enable `local_browser` in the intended
agent's tool policy alongside its existing tools. The desktop app must include
the matching local browser bridge.

Open a browser tab in the desktop chat and send a message asking the agent to
use that tab. The plugin binds the message to the signed-in desktop connection.
The app checks which tab is visible before each action. The existing `browser`
tool provides Gateway browsing.

## Ask Agent

Install and enable the ClawHub plugin on the Gateway. Open its Control UI in a
Linux desktop build that supports the Ask Agent bridge. The installed plugin
shows Ask Agent as soon as the browser pane opens. It becomes available when
a local page loads. Confirm a note to attach the marked screenshot to your chat draft.
A compatible WebKit bridge reports failed loads so the toolbar can offer Annotate. Reconnect the desktop after an upgrade to load the
current plugin interface. Browser-only clients continue to use Gateway tabs.

ClawHub releases use the existing `@arcforgelabs/openclaw-robo-local-browser` listing,
which owns the runtime ID. Upgrades keep the `local_browser` tool and its existing policy.
