# Role: agent-node

Configures `prod-arc-node`, Arc's worker host (Security 5, platform#6). The
host comes from [`tofu/prod-arc-node`](../../../tofu/prod-arc-node/README.md).
It takes over Arc's browser and unattended shell work from the "X Forge" node
on workstation-01-x-forge. It does not take Ollama, the workstation's files or
its signed-in browser profile.

| Part | How |
|---|---|
| OpenClaw | **Stock install, stock updates.** OpenClaw's own installer (`openclaw.ai/install-cli.sh --version <Haven's version> --runtime-only`) runs once as the `openclaw-node` user, into `~/.openclaw`, with its own Node.js (the installer checks its SHA-256). Then `openclaw node install --host prod-arc-haven.tail652898.ts.net --port 443 --tls --display-name prod-arc-node` writes the stock user unit. The stock node update (`nodeHost.autoUpdate`) stays on: it waits until the node is idle, activates at most every 12 hours and keeps the pairing. `versions.yaml` records the first install only |
| Arc Forge additions | One drop-in on the stock unit (`openclaw-node.service.d/arcforge.conf`: the display and a hardening baseline), a user unit for the hidden display, settings set with `openclaw config set`, and the node's local exec approvals. Nothing else touches OpenClaw's files |
| Chromium and Xvfb | Debian 13 packages at the versions in `versions.yaml` (`apt`), held. Chromium runs headful on the hidden display `:99`, as on the workstation |
| Tailscale | Installed and held at first boot (tofu stack). This role checks the version |
| Network | Nothing listens except tailscaled. sshd is masked. The play fails if any other TCP port listens outside loopback. `agent-node-egress.service` (nftables) stops the node user from reaching link-local addresses (the Linode metadata service) and private networks; the tailnet stays open |
| Updates | Unattended security updates for every other package. Lingering keeps the user service running with nobody signed in |

Base tools for shell work (`agent_node_shell_packages`: git, curl, jq,
python3, ripgrep and others) come from Debian's signed archive and follow its
security updates.

## No secrets on this host

The host holds one secret: the node's own pairing identity (its device key
pair and device token) in `~/.openclaw/state/openclaw.sqlite`. This role never
reads or writes it. It holds no gateway token, no provider key, no workstation
file and no signed-in browser profile. Disk encryption is on (tofu stack).

That is why its exec approvals are `security: full`, `ask: off`
(`agent_node_exec_approvals`): Arc's cron shell work runs with nobody
watching, and an allowlist breaks on the first new program. The boundary is
the VM, not the approvals. Set on this node only.

## Hardening baseline

The drop-in gives the stock unit `NoNewPrivileges`, a system call filter,
the address families Chromium needs, only the user, PID and network
namespaces that Chromium's sandbox needs, no set-user-ID files, no realtime,
no core dumps and a memory cap. The browser runs with its sandbox on
(`browser.noSandbox: false`).

A user unit cannot use the directives that need root: `ProtectSystem`,
`ProtectHome`, `PrivateTmp`, `PrivateDevices`, `CapabilityBoundingSet`,
`IPAddressDeny` and others. That loss is accepted. The isolation boundary is
the dedicated VM, the tailnet grant (443 to Haven only), the egress guard and
no secrets on the host.

Not set, on purpose: `MemoryDenyWriteExecute` (Node.js and Chromium compile
JavaScript at run time) and a filter on `@mount` or `@privileged` (Chromium's
sandbox calls `chroot` inside its own user namespace). If Chromium's sandbox
fails at the gate, widen the system call filter. Never set `noSandbox: true`.

## Running it

On prod-forge-gateway, from a copy of a merged commit, after the tofu stack
is applied and the host shows in `tailscale status`:

```bash
cd ansible
ansible-playbook playbooks/agent-node.yml --check --diff
ansible-playbook playbooks/agent-node.yml --diff
```

The play needs no SOPS key: it handles no secret. Every live run gets a
deploy record (docs/tracking.md). A second run does not reinstall OpenClaw or
move its version; the stock update does that.

## Pairing

The node holds no gateway token. It pairs with Arc's Gateway as a new device,
and Claw manager approves it on Haven.

**Expect the first connect to be refused.** Haven's Gateway uses
`trusted-proxy` auth behind Tailscale Serve. X Forge is Samuel's own device,
so Serve adds his identity header. prod-arc-node is a tagged device
(`tag:agent-node`), and Serve sends no user identity for tagged devices. So
the setup link below is the likely path.

1. The role starts the stock node service. At first start the node makes its
   device identity and connects to `prod-arc-haven.tail652898.ts.net:443`
   over the tailnet. It keeps retrying, at most every 30 seconds.
2. **If Haven shows a request**, Claw manager approves it on Haven:

   ```bash
   openclaw devices list                     # a node request from prod-arc-node
   openclaw devices approve <deviceRequestId>
   openclaw nodes pending                    # its command surface
   openclaw nodes approve <nodeRequestId>    # system.run needs operator.admin
   ```

   Approve only a request whose display name is `prod-arc-node` and whose
   address is prod-arc-node's tailnet address.
3. **If Haven refuses the connect** (the likely case): Claw manager makes a
   node setup link on Haven (single use, 10 minutes; from the command line if
   Haven's CLI can make it, otherwise from the Control UI Devices page). Then,
   on the node, as `openclaw-node`, over Tailscale SSH (Samuel's check-mode
   sign-in):

   ```bash
   openclaw node stop
   openclaw node run --pair "oc-pair://<setup-code>"   # until it shows paired, then Ctrl-C
   openclaw node start
   ```

   The setup code is spent at once. The node keeps only its pairing identity.
   Administrator-minted enrollment approves the first command surface.
4. Claw manager checks `openclaw nodes describe --node prod-arc-node`, then
   moves Arc's browser to the new node:

   ```bash
   openclaw config set gateway.nodes.browser.node prod-arc-node
   ```

   It is "X Forge" today. The change hot-reloads, with no Gateway restart.
5. After the move, Claw manager removes `system.execApprovals.set` from
   Haven's `gateway.nodes.commands.allow`, so that Haven cannot change this
   node's approvals from a distance.

To revoke: `openclaw nodes remove --node prod-arc-node` on Haven. To pair
again from scratch: stop the service, delete `~/.openclaw/state/` as
`openclaw-node`, start it, and pair again.

## Gate

The gate of platform#6: Arc runs a browser task and an unattended shell task
on prod-arc-node, while the workstation's node is stopped. Record each step's
output in the step issue.

**Before**

1. On the workstation, stop Arc's old node. Leave it installed and paired
   for two weeks (the way back):

   ```bash
   systemctl --user stop openclaw-node.service openclaw-agent-display.service
   ```

2. On Haven, `openclaw nodes status` shows `prod-arc-node` connected and
   paired, and "X Forge" disconnected.
   `openclaw config get gateway.nodes.browser.node` prints `prod-arc-node`.
3. **Which side decides the sandbox.** Haven's own config has
   `browser.noSandbox: true`. In OpenClaw 2026.10.2 the node starts its
   browser from its own config (`register.runtime.js`:
   `ensureBrowserControlService` reads the node's `loadBrowserConfigForRuntimeRefresh()`;
   the launcher adds `--no-sandbox` only when that config says so). So
   Haven's value should not apply. Check it: while Arc's browser is open, run
   `pgrep -a chromium | grep -c -- --no-sandbox` on the node. Pass: `0`.
   If it is not `0`, stop the gate and report it; do not change the node.

**Browser task**

4. Ask Arc, in a real turn: "Open https://example.com in your browser, tell
   me the page title and send me a screenshot."
   Pass: the title is "Example Domain", the screenshot shows the page, and the
   node's journal (`journalctl --user -u openclaw-node` as `openclaw-node`)
   shows the browser request at that time.
5. Ask Arc to open each page behind a bot check that it uses from the
   workstation (Cloudflare, Google and similar). A Linode address is scored
   as a datacenter and gets more checks than the workstation's home
   connection. Pass: the pages load. **If a site blocks the new host:** X
   Forge stays paired for those sites only, and the issue records each one.
   Traffic never goes through the home network: that would bring the
   workstation dependency back.

**Unattended shell task**

6. Make a one-off Arc cron job that runs, with nobody watching, a shell
   command on the node (`exec` with `host=node`):
   `uname -n; id -un; pwd; date -u`.
   Pass: the output is `prod-arc-node`, `openclaw-node`, the node's home and
   the time, with no approval prompt. Then delete the job.

**Limits hold**

7. Ask Arc to run on the node:
   `curl -sS -m 5 http://169.254.169.254/ || echo blocked` and
   `curl -sS -m 5 https://prod-forge-gateway.tail652898.ts.net:8443/ || echo blocked`.
   Pass: both print `blocked`.
8. On the gateway: `tailscale status` lists prod-arc-node with
   `tag:agent-node`. From the internet, `nc -vz -w 5 <public IPv4> 22` times
   out.

The gate passes when steps 2 to 8 pass, with any blocked sites from step 5
listed and left on X Forge. If it fails, take the way back.

## Way back

On the workstation, start `openclaw-agent-display.service` and
`openclaw-node.service` again. On Haven, set `gateway.nodes.browser.node`
back to `X Forge`. The workstation units stay installed for two weeks after
the gate passes.

## Versions

- **OpenClaw:** the stock node update moves it. `versions.yaml` records the
  first install. If the node must stay on a release, hold it with the stock
  setting (`nodeHost.autoUpdate.enabled: false`, or an `update.channel` pin)
  and record why in the step issue and the change register.
- **Chromium and Xvfb:** Debian keeps only the newest version in its
  security suite. When a fix replaces the pinned one, the play stops. Move
  the pin to the version that `apt-cache policy chromium` shows.

## Not verified

Nothing here has run on a host. Not proven: that Chromium's sandbox starts
under the drop-in's namespace and system call limits (a local test could not
model Debian: Ubuntu's AppArmor blocks user namespaces for unconfined
programs); which pairing path Haven accepts; that the stock installer and
`openclaw node install` run cleanly as a system user under Ansible; the gate
itself.
