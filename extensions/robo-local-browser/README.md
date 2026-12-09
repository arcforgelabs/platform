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
