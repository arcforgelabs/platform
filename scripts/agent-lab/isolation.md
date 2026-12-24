# New-box isolation lab

Run `sudo bash scripts/agent-lab/isolation` from this checkout in the same WSL distro as the sealed Platform 7 agent lab. It requires that lab's Ubuntu base, OpenClaw runtime, managed images, local transport and KVM. It creates a private fourth overlay under /var/lib/arc-agent-vms/isolated-install. Only the guest SSH port is forwarded to 127.0.0.1:22518. The fixture uses a synthetic, guest-only proxy identity and a scripted model. Never connect this fixture to an actual router, public tunnel, customer or identity provider. It installs Ubuntu packages and checks public package registries. It makes no paid model call.

The sealed image already contains the openclaw user and managed images. The play exercises first-install detection with an unused identity, rechecks the real account against the persisted profile, and loads those exact images into a new unprivileged engine. This is a test of the isolation portion of the role on the staging base. It does not test a bare VPS build, live SSO, channel delivery, provider plugins, offsite restore, or paid inference.

A pass requires native config validation, sandbox policy checks for main, dashboard and scheduled session keys, a real Gateway HTTP turn, a workspace write, a Python virtual environment, a sandbox browser tab, a policy refusal for the host browser and a subsequent unprivileged shell result. No production secrets or customer sessions are loaded. The dashboard and scheduled checks evaluate policy without scheduling any jobs.

Use `sudo bash scripts/agent-lab/isolation stop` to shut down only the isolation VM. Run the test again to boot the same disk and verify reapplication. The existing three preview guests and their transport are independent.

## Native Systems desktop

For the fresh customer installation profile, Ansible prepares a stock TigerVNC/XFCE server in its own rootless container. [OpenClaw Host Desktop](https://docs.openclaw.ai/gateway/config-browser-ui-desktop#desktop) attaches to the authenticated loopback port. The OpenClaw Systems panel handles viewing, control and access checks. No standalone viewer or custom desktop command is required. Tests use synthetic profiles, read/write device enrollment without admin grants and the existing Platform role reconciler. The lab's loopback proxy configuration belongs only on the disposable VM.

Use **Settings → Labs → Host Desktop** to disable the panel. A new box with the desktop option disabled starts without the service. Ansible keeps the desktop home volume when it removes the container. The desktop is a single per-box display for administrators. It has its own home and shares no files with an agent session. Both run as UID 1000 with a read-only system filesystem, no Linux capabilities, no new privileges and no Docker socket. Only the desktop's VNC authentication file is mounted from the host. The published port is bound to 127.0.0.1. Docker handles port forwarding inside its private network.

The [OpenClaw computer tool](https://docs.openclaw.ai/nodes/computer-use) controls a supported native display or paired device. A VNC attachment alone does not provide that capability. Do not turn on Gateway-managed mode to provide it. That would place the desktop under the service account. Agent browser use continues through the native sandbox browser.

## Native maintenance

The isolated profile starts with OpenClaw's full tool profile, adds the gateway tool to the sandbox policy and retains owner and tool restrictions. Use the standard owner [update command](https://docs.openclaw.ai/tools/slash-commands) or request an update in chat. The Gateway checks permission and handles the operation as the service user. Disable restart and update admission with `commands.restart: false` and deny `gateway` in OpenClaw tool settings to restrict the tool itself. [Doctor](https://docs.openclaw.ai/cli/doctor) is an operator CLI on the installed runtime. A sandbox terminal cannot modify the host installation directly.

The sealed guest uses the preinstalled package for reproducibility. The test checks tool availability, without updating that package or simulating approval. Subsequent lab runs verify a local backup and restore. The lab uses the role default. Only an installed production cut changes new installs. The existing three preview machines and existing installations keep their settings.
