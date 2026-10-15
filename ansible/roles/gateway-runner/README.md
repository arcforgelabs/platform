# gateway-runner

The GitHub Actions runner for `arcforgelabs/platform` on prod-forge-gateway
(GitOps 2, platform#17). It runs the plan for each pull request. Later steps
add the apply on merge and the drift jobs.

## What it installs

| Item | Where | Owner |
|---|---|---|
| Account `platform-runner`, uid 1990, no login, no other groups | home `/var/lib/platform-runner` (`root:root 0755`); it writes only in `runner/`, made fresh for each job, where `HOME` points | root (home), itself (`runner/`) |
| Every tool in `versions.yaml` `tools`, each checked against its SHA-256 before use | `/opt/platform-tools/<tool>-<version>/`, linked from `/opt/platform-tools/bin/` | root, `0755`, closed to others |
| The Actions runner from `versions.yaml` `runner` | `/opt/platform-runner/actions-runner-<version>/` | root |
| `platform-runner.service` | `/etc/systemd/system/` | root |
| `platform-runner-prepare`, `platform-github-token`, `platform-tofu-sandbox` | `/usr/local/libexec/platform-runner/` | root |
| `platform-tofu` | `/usr/local/sbin/` | root |
| Sudo rule: `platform-runner` may run `platform-tofu plan tofu/*` and nothing else | `/etc/sudoers.d/platform-runner` | root |
| One encrypted state passphrase per stack, from `secrets/tofu-state/<stack>.sops.yaml` | `/etc/arcforge/platform/tofu-state/` (`0700`) | root |
| The addresses no job or plan may reach (`platform_ip_deny` plus every address of the host, from facts) | `/etc/arcforge/platform/ip-deny` | root |
| Lock directory for applies, `root:root 0700` | `/run/platform-tofu`, from `/etc/tmpfiles.d/platform-tofu.conf` | root |

uid 1990 is fixed because uid 999 is taken twice on this host (audit T18 in
infrastructure `servers/prod-forge-gateway/docs/host-audit-2026-10-14.md`).
The role stops if another account holds 1990.

## How a job runs

1. `platform-runner-prepare` runs as root before each start. It reads the
   GitHub App key, gets a token for this repo only, and registers a
   just-in-time runner with the labels `self-hosted`, `Linux`, `X64`,
   `platform-gateway`. GitHub makes it ephemeral: it takes one job and exits.
2. The runner runs from a fresh copy of root-owned hard links in
   `runner/`. A job can add files but cannot change the runner's own files.
   After the job, systemd kills every process the job left, the copy is
   deleted, and the next start registers a new runner. The home above
   `runner/` is root's, and prepare refuses to run if it is not; it removes
   the old copy and makes the new one without following any symlink.
3. The runner user holds no credential. A plan step runs
   `sudo platform-tofu plan tofu/<stack>`. `platform-tofu` reads the stack's
   read-only keys and decrypts the state passphrase as root, then starts
   OpenTofu in a throwaway systemd unit as a dynamic user. Root never reads
   the checkout: the runner user packs it with `tar`, and the unit unpacks it
   from stdin, so no path is checked and then bound. The unit cannot see
   `/etc/arcforge` and gets the two values as systemd credentials, which
   exist only while it runs. A plan gets only its own stack's passphrase and
   keys. **Limit (open issue):** a branch can edit the workflow and so choose
   which stack it plans.
4. Before it runs anything as root, `platform-tofu` checks that each
   directory on its `PATH`, each tool it calls and every directory above
   them is root-owned and closed to others, and runs `sops` from `/`.
5. Neither the runner unit nor a plan unit can connect to loopback (except
   the DNS stub `127.0.0.53`), link-local, private, Docker, WireGuard or
   tailnet addresses, or any address of the gateway, IPv4 or IPv6. Internet
   egress stays open: GitHub, the registry and provider APIs have no fixed
   address list. Both units may open IPv4, IPv6 and Unix sockets only. The
   runner unit needs Unix sockets because `sudo platform-tofu` inside it must
   reach systemd; the Tailscale, Docker, containerd and per-user sockets are
   hidden from it.
   A plan unit runs pull-request code, so it gets no host socket at all: its
   `/run` (and so `/var/run`) is an empty read-only tmpfs. Only its two
   credentials and `/run/systemd/resolve/stub-resolv.conf` (where
   `/etc/resolv.conf` points, for DNS through `127.0.0.53`) are bound in;
   systemd also adds its own `/run/systemd/incoming`, which the unit cannot open. It needs Unix
   sockets only because OpenTofu talks to each provider over one in the
   unit's private `/tmp`. The checkout, `HOME` and the providers are in that
   private `/tmp`, which systemd deletes when the unit ends; the host's `/run`
   is mounted `noexec`, and a provider is a program.
   **Remaining risk:** abstract Unix sockets are not files, so an empty `/run`
   does not hide them; they belong to the network namespace, which a plan
   unit shares with the host because it needs the internet. On 2026-10-15
   one host process listened on one: `systemd` (`@ISCSIADM_ABSTRACT_NAMESPACE`,
   the iSCSI admin socket). Check again with `ss -xlp | grep '@'` when
   services change. `tests/plan-unit-live.sh` proves the rest on the host.
6. `apply` and `tofu` lock each stack in `/run/platform-tofu/` (`root:root
   0700`, from tmpfiles.d) and refuse to run if that directory is anything
   else.

The runner is registered on the repo, so no other repo can send it a job.
`platform-gateway` is its own label; the field runner on this host uses
`arcforge-gateway`.

## Credentials it reads

Names only. Each file is `root:root 0600` in `/etc/arcforge/secrets/platform/`.
The role makes the directories and never writes a value.

| File | Holds | Read by | Made by |
|---|---|---|---|
| `github-app.json` | `app_id`, `installation_id` (not secret) | prepare, `platform-github-token` | Samuel's App setup, below |
| `github-app.pem` | The App's private key | same | same |
| `plan/<stack>.env` | Read-only keys for one stack's plan | `platform-tofu plan` | The stack's README |
| `apply/<stack>.env` | Write keys for one stack | `platform-tofu apply` and `tofu`, root shell only | The stack's README |
| `/etc/arcforge/secrets/sops/platform.agekey` (outside this directory) | The gateway's SOPS key; decrypts the state passphrases | `platform-tofu`, `scripts/openbao/` | By hand, once (below) |

Allowed names in an `.env` file: `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `GITHUB_TOKEN`, `GITHUB_OWNER`, `TF_VAR_*`, and
`GITHUB_APP_PERMISSIONS` (for example `administration=read`), which mints a
token from the App for that run instead of storing one.

## Tests

`tests/symlink-attack.sh` runs the attacks from the security reviews in a
throwaway container, and checks that each one fails:

- a job swaps `runner/` (or a directory inside it) for a symlink to
  `/opt/platform-tools/bin`, hoping root follows it and gives the tools to the
  runner user;
- `platform-tofu` runs with a tools path another user can write;
- the runner user asks sudo for anything but `platform-tofu plan tofu/<stack>`;
- a plan tries to make root read the checkout (a symlink to a root-only file,
  a directory only root could read) or to race a path check (no path is
  bound at all now);
- a job pre-creates an apply lock or plants a link in `/run/lock`.

The **Role tests** workflow runs it on every pull request as the required
check `role-test`.

```bash
docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" ubuntu:24.04 /role/tests/symlink-attack.sh
```

## The GitHub App

The runner registers itself with a GitHub App, so no person's token is on the
host. The App needs one permission, **Administration: read and write**, on
`arcforgelabs/platform` only.

GitHub makes Apps only in the web console. This is a hand step and needs
Samuel's GitHub sign-in:

1. Create the App `arcforge-platform-runner` in the arcforgelabs organisation:
   no webhook, permission Administration read and write, installable on this
   organisation only. Install it on `arcforgelabs/platform` only.
2. Generate a private key. The browser saves it in the workstation's
   downloads. Move it to the gateway at once and delete the local copy:
   `ssh prod-forge-gateway 'install -m 0600 -o root -g root /dev/stdin /etc/arcforge/secrets/platform/github-app.pem' < key.pem && shred -u key.pem`.
3. Write `github-app.json` (`{"app_id": ..., "installation_id": ...}`) the same
   way. It holds ids only.

The key gives administration of this one repo, not a provider. It is still a
credential, so the local copy must not outlive step 2.

## Run it

On prod-forge-gateway, as root, from a copy of merged `main`, in `ansible/`
(the inventory runs the gateway with `ansible_connection: local`):

```bash
ansible-playbook playbooks/gateway-runner.yml --check --diff
ansible-playbook playbooks/gateway-runner.yml --diff
```

The runner starts only when the App key is on the host. Plans also need the
gateway's SOPS key (below). Every run on the live host gets a
deploy record issue (docs/tracking.md).

## The gateway's SOPS key

Make it once, after the first role run, with the role's `age-keygen`. Print
only its public recipient, for `.sops.yaml`:

```bash
umask 077
install -d -o root -g root -m 0700 /etc/arcforge/secrets/sops
/opt/platform-tools/bin/age-keygen -o /etc/arcforge/secrets/sops/platform.agekey 2>/dev/null
/opt/platform-tools/bin/age-keygen -y /etc/arcforge/secrets/sops/platform.agekey
```

Nothing else makes it. `scripts/openbao/gateway-bootstrap.sh` reuses it and
stops if it is missing or not root-owned `0600` in a `0700` folder
(`scripts/openbao/test-gateway-key.sh`). A new key would leave every file
encrypted to the old one unreadable here, so replacing it is a rotation: add
the new recipient, `sops updatekeys` every file, then remove the old one.

## Way back

```bash
systemctl disable --now platform-runner.service
rm -f /etc/systemd/system/platform-runner.service /etc/sudoers.d/platform-runner /usr/local/sbin/platform-tofu
rm -rf /usr/local/libexec/platform-runner /opt/platform-runner /opt/platform-tools /var/lib/platform-runner /etc/arcforge/platform
userdel platform-runner
```

Then remove the runner from the repo's Actions settings, and revoke the App
key in GitHub.
