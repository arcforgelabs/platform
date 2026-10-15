# Role: agent-node

Configures `prod-arc-node`, Arc's worker host (Security 5, platform#6). The
host comes from [`tofu/prod-arc-node`](../../../tofu/prod-arc-node/README.md).
It takes over Arc's browser and unattended shell work from the "X Forge" node
on workstation-01-x-forge. It does not take Ollama, the workstation's files or
its signed-in browser profile.

| Part | How |
|---|---|
| OpenClaw | The stock npm package, at the version on prod-arc-haven (`versions.yaml`, `agent-node.openclaw`). `npm ci` installs it from `files/openclaw/package-lock.json`, which pins all 562 packages by integrity hash (150 of them are bundled inside a pinned parent package), into `/opt/openclaw/<version>` (root-owned). Self-update is off three ways: `OPENCLAW_NO_AUTO_UPDATE=1`, `update.checkOnStart: false` and `nodeHost.autoUpdate.enabled: false` |
| Node.js | The official 24 LTS build, checked by sha256 (`agent-node.nodejs`), in `/opt/nodejs` |
| Chromium and Xvfb | Debian 13 packages at the versions in `versions.yaml` (`apt`), held. Chromium runs headful on the hidden display `:99`, as on the workstation |
| Tailscale | Installed and held at first boot (tofu stack). This role checks the version |
| Units | `openclaw-agent-display.service` (Xvfb) and `openclaw-node.service` (`openclaw node run`, the same command that `openclaw node install` writes). Both run as `openclaw-node`, which owns only `/var/lib/openclaw-node` |
| Network | Nothing listens except tailscaled. sshd is masked. The play fails if any other TCP port listens outside loopback |
| Updates | Unattended security updates for every other package |

Base tools for shell work (`agent_node_shell_packages`: git, curl, jq,
python3 and others) come from Debian's signed archive and follow its security
updates, as on the OpenBao host. Only the parts above are pinned.

## Hardening baseline

Both units run with no capabilities, `NoNewPrivileges`, a read-only system
(`ProtectSystem=strict`, `ProtectHome`), private `/tmp` and devices, kernel
and control-group protection, a system call filter, no core dumps and a
memory cap. The node host also:

- writes only `/var/lib/openclaw-node` and its private `/tmp`. Arc's shell
  work runs under the same limits.
- may make only user, PID and network namespaces, which Chromium's sandbox
  needs. The browser runs with its sandbox on (`browser.noSandbox: false`).
- cannot reach link-local addresses (the Linode metadata service, which still
  holds the spent join key) or private networks.

Not set, on purpose: `MemoryDenyWriteExecute` (Node.js and Chromium compile
JavaScript at run time) and a filter on `@mount` or `@privileged` (Chromium's
sandbox calls `chroot` inside its own user namespace).

The host holds one secret: the node's pairing identity (its device key pair
and device token) in `/var/lib/openclaw-node/.openclaw/state/openclaw.sqlite`.
This role never reads or writes it. Disk encryption is on (tofu stack).

## Running it

On prod-forge-gateway, from a copy of a merged commit, after the tofu stack
is applied and the host shows in `tailscale status`:

```bash
cd ansible
ansible-playbook playbooks/agent-node.yml --check --diff
ansible-playbook playbooks/agent-node.yml --diff
```

The play needs no SOPS key: it handles no secret. Every live run gets a
deploy record (docs/tracking.md).

## Pairing

The node holds no gateway token. It pairs with Arc's Gateway as a new device,
and Claw manager approves it on Haven. Samuel types nothing.

1. The role starts `openclaw-node.service`. At first start the node makes its
   device identity and connects to `wss://prod-arc-haven.tail652898.ts.net:443`
   over the tailnet. It keeps retrying, at most every 30 seconds, until it is
   approved.
2. **Claw manager**, on Haven:

   ```bash
   openclaw devices list                     # a node request from prod-arc-node
   openclaw devices approve <deviceRequestId>
   openclaw nodes pending                    # its command surface
   openclaw nodes approve <nodeRequestId>    # system.run needs operator.admin
   openclaw nodes describe --node prod-arc-node
   ```

   Approve only a request whose display name is `prod-arc-node` and whose
   address is prod-arc-node's tailnet address (`tailscale status` on Haven).
3. **Claw manager** moves Arc's browser to the new node, on Haven:

   ```bash
   openclaw config set gateway.nodes.browser.node prod-arc-node
   ```

   It is "X Forge" today. The change hot-reloads, with no Gateway restart.
4. **Claw manager** sets the node's exec approvals for Arc's unattended shell
   work (the node's local `exec_approvals_config`; see OpenClaw
   `tools/exec-approvals`). This role does not set them.

If Haven refuses an unpaired node (its Gateway auth is `trusted-proxy`, and
OpenClaw's docs say a new node cannot send the proxy's identity headers), use
the one-paste setup link instead: Claw manager makes a "Node host" setup link
in Haven's Control UI (single use, 10 minutes) and runs
`openclaw node run --pair <link>` once on the node, as `openclaw-node`, over
Tailscale SSH. That needs Samuel's check-mode sign-in. The setup code is
spent at once; the node keeps only its pairing identity.

To revoke: `openclaw nodes remove --node prod-arc-node` on Haven. To pair
again from scratch: stop the unit, delete
`/var/lib/openclaw-node/.openclaw/state/`, start the unit, and approve again.

## Gate

The gate of platform#6: Arc runs a browser task and an unattended shell task
on prod-arc-node, while the workstation's node is stopped. Record each step's
output in the step issue.

**Before**

1. On the workstation, stop Arc's old node. Leave it installed for two
   weeks (the way back):

   ```bash
   systemctl --user stop openclaw-node.service openclaw-agent-display.service
   ```

2. On Haven, `openclaw nodes status` shows `prod-arc-node` connected and
   paired, and "X Forge" disconnected.
   `openclaw config get gateway.nodes.browser.node` prints `prod-arc-node`.

**Browser task**

3. Ask Arc, in a real turn: "Open https://example.com in your browser, tell
   me the page title and send me a screenshot."
   Pass: the title is "Example Domain", the screenshot shows the page, and
   `journalctl -u openclaw-node` on prod-arc-node shows the browser request at
   that time.
4. Ask Arc to open one page behind a Cloudflare bot check that it used from
   the workstation. Pass: the page loads. A Linode address gets more bot
   checks than the workstation's home connection; if this fails, say so in
   the issue. It is a known risk of moving the browser off a home address.

**Unattended shell task**

5. Make a one-off Arc cron job that runs, with nobody watching, a shell
   command on the node (`exec` with `host=node`):
   `uname -n; id -un; pwd; date -u`.
   Pass: the output is `prod-arc-node`, `openclaw-node`,
   `/var/lib/openclaw-node` and the time, with no approval prompt. Then
   delete the job.

**Limits hold**

6. Ask Arc to run on the node:
   `curl -sS -m 5 http://169.254.169.254/ || echo blocked` and
   `curl -sS -m 5 https://prod-forge-gateway.tail652898.ts.net:8443/ || echo blocked`.
   Pass: both print `blocked`.
7. On the gateway: `tailscale status` lists prod-arc-node with
   `tag:agent-node`. From the internet, `nc -vz -w 5 <public IPv4> 22` times
   out.

The gate passes when steps 2 to 7 pass. If it fails, take the way back.

## Way back

On the workstation, start `openclaw-agent-display.service` and
`openclaw-node.service` again. On Haven, set `gateway.nodes.browser.node`
back to `X Forge`. The workstation units stay installed for two weeks after
the gate passes.

## Moving a version

- **OpenClaw:** it moves with Haven, never alone. Change
  `agent-node.openclaw` in `versions.yaml` and make the lock file again with
  the new version in `files/openclaw/package.json`:

  ```bash
  cd ansible/roles/agent-node/files/openclaw
  npm install --package-lock-only --ignore-scripts --no-audit --no-fund
  ```

  Check that the lock's `node_modules/openclaw` integrity equals the npm
  registry's. The play stops if the lock and `versions.yaml` disagree.
- **Chromium and Xvfb:** Debian keeps only the newest version in its
  security suite. When a fix replaces the pinned one, the play stops. Move
  the pin to the version that `apt-cache policy chromium` shows.
- **Node.js:** a new 24 LTS, with the sha256 from nodejs.org's
  `SHASUMS256.txt`.

## Not verified

Nothing here has run on a host. Not proven: that Chromium's sandbox starts
under the unit's namespace and system call limits (a local test could not
model Debian: Ubuntu's AppArmor blocks user namespaces for unconfined
programs); that Haven admits an unpaired node in `trusted-proxy` mode; and
that `openclaw node run` from a system unit behaves as from the stock user
unit.
