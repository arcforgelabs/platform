# New-box isolation lab

Run `sudo bash scripts/agent-lab/isolation` from this checkout in the same WSL distro as the sealed Platform 7 agent lab. It requires that lab's Ubuntu base, OpenClaw runtime, managed images, local transport and KVM. It creates a private fourth overlay under /var/lib/arc-agent-vms/isolated-install. Only the guest SSH port is forwarded to 127.0.0.1:22518. The fixture uses a synthetic, guest-only proxy identity and a scripted model. Never connect this fixture to an actual router, public tunnel, customer or identity provider. It installs Ubuntu packages and checks public package registries. It makes no paid model call.

The sealed image already contains the openclaw user and managed images. The play exercises first-install detection with an unused identity, rechecks the real account against the persisted profile, and loads those exact images into a new unprivileged engine. This is a test of the isolation portion of the role on the staging base. It does not test a bare VPS build, live SSO, channel delivery, provider plugins, offsite restore, or paid inference.

A pass requires native config validation, sandbox policy checks for main, dashboard and scheduled session keys, a real Gateway HTTP turn, a workspace write, a Python virtual environment, a sandbox browser tab, a policy refusal for the host browser and a subsequent unprivileged shell result. No production secrets or customer sessions are loaded. The dashboard and scheduled checks evaluate policy without scheduling any jobs.

Use `sudo bash scripts/agent-lab/isolation stop` to shut down only the isolation VM. Run the test again to boot the same disk and verify reapplication. The existing three preview guests and their transport are independent.

## Deployment boundary

With `openclaw_gateway_isolation_rollout: true` the new-customer role recognizes a fresh host before creating its account and stores a root-owned profile marker. Never create this marker by hand on existing boxes. The new profile uses the [OpenClaw Docker backend](https://docs.openclaw.ai/gateway/sandboxing/docker-backend), [rootless Docker](https://docs.docker.com/engine/security/rootless/), [per-session exec](https://docs.openclaw.ai/tools/exec) and a sandbox browser. The [computer tool](https://docs.openclaw.ai/nodes/computer-use) cannot enforce terminal command approvals inside a full desktop. No host display is provisioned. A restricted user therefore receives no general desktop in this stage.

## Full-shell desktop and repair

The disposable guest has exactly one synthetic operator with unrestricted execution **inside the sandbox**. Only this fixture gets the XFCE image. Run `sudo bash scripts/agent-lab/isolation-view` from WSLg with TigerVNC Viewer and socat installed. Close the window to disconnect. The viewer uses a private Unix socket over pinned SSH. Host desktop control, TCP VNC and clipboard forwarding are disabled. The OpenClaw browser stays separate. The test uses VNC keystrokes to compare the terminal with the agent shell, including Linux namespaces and capabilities.

A general desktop gives arbitrary command execution. Never attach it to browser-only, command-list or per-command approval sessions. Customer-facing integration must verify the signed-in user, the session and unrestricted shell permission on attach and disconnect on revocation. The fixture has no public entry point or Systems UI integration.

Either shell can run `arc-desktop repair`. The request alone has no authority. For a pending request in this single-session lab only, the operator can run `sudo bash scripts/agent-lab/isolation approve-repair` once. The controller checks for a request and consumes a separate one-use grant. An installer account restores the sealed 2026.12.17 package in a second directory and switches the link. A failed gateway health check triggers rollback. The automated test simulates this operator decision after checking denial. No user-provided command, path, URL or package is accepted.

Rerunning the test stops the gateway, discards the synthetic shell and its temporary desktop files, and recreates the shell on demand. Save work in /workspace before a rerun. On subsequent runs [OpenClaw backup](https://docs.openclaw.ai/cli/backup) creates and verifies a temporary archive and restores it to a fresh directory. The test compares config and both terminal results. An unreadable private workspace file can still block this backup. Do not loosen permissions to make it pass.

## Before release

Keep rollout off. This lab exercises the isolation tasks separately from the full VPS installer. Verify a clean VPS install, real role and session lifecycles, additional workspaces, channel integrations, native backends and operator-granted repair policy. The Gateway and trusted plugins still run as the service user. Move backup credentials and encrypted archives to independent storage and verify disaster recovery. The [private workspace mode](https://docs.openclaw.ai/gateway/sandboxing/workspace-access) exposes no shared agent directory. Existing folders do not inherit later permission changes.
