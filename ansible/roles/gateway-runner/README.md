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
| The host's age identity, made on the host if it is missing | `/etc/arcforge/secrets/platform/age-identity.txt` (`0600`); public recipient in `/etc/arcforge/platform/age-recipient.txt` | root |
| One encrypted state passphrase per stack, from `secrets/tofu-state/<stack>.sops.yaml` | `/etc/arcforge/platform/tofu-state/` (`0700`) | root |
| The addresses no job or plan may reach (`platform_ip_deny`) | `/etc/arcforge/platform/ip-deny` | root |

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
   OpenTofu in a throwaway systemd unit as a dynamic user that sees the
   checkout read-only, cannot see `/etc/arcforge`, and gets the two values as
   systemd credentials. The values exist only while that unit runs. A plan
   gets only its own stack's passphrase and keys.
4. Before it runs anything as root, `platform-tofu` checks that each
   directory on its `PATH`, each tool it calls and every directory above
   them is root-owned and closed to others, and runs `sops` from `/`.
5. Neither the runner unit nor a plan unit can connect to loopback (except
   the DNS stub `127.0.0.53`), link-local, private, Docker, WireGuard or
   tailnet addresses, or the gateway's public address. Internet egress stays
   open: GitHub, the registry and provider APIs have no fixed address list.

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
| `age-identity.txt` | This host's age key | `platform-tofu` | This role |

Allowed names in an `.env` file: `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `GITHUB_TOKEN`, `GITHUB_OWNER`, `TF_VAR_*`, and
`GITHUB_APP_PERMISSIONS` (for example `administration=read`), which mints a
token from the App for that run instead of storing one.

## Tests

`tests/symlink-attack.sh` runs, in a throwaway container, the attack from the
security review: a job swaps `runner/` (or a directory inside it) for a
symlink to `/opt/platform-tools/bin`, hoping root follows it and gives the
tools to the runner user. It checks that each attempt fails and that
`platform-tofu` refuses a tools path another user can write. The **Role
tests** workflow runs it on each pull request that changes this role.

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

From a checkout of merged `main`, in `ansible/`:

```bash
ansible-playbook playbooks/gateway-runner.yml --check --diff
ansible-playbook playbooks/gateway-runner.yml --diff
```

The first run prints the host's age recipient. Put it in
`secrets/host-recipients/prod-forge-gateway.txt` by pull request. The runner
starts only when the App key is on the host. Every run on the live host gets a
deploy record issue (docs/tracking.md).

## Way back

```bash
systemctl disable --now platform-runner.service
rm -f /etc/systemd/system/platform-runner.service /etc/sudoers.d/platform-runner /usr/local/sbin/platform-tofu
rm -rf /usr/local/libexec/platform-runner /opt/platform-runner /opt/platform-tools /var/lib/platform-runner /etc/arcforge/platform
userdel platform-runner
```

Then remove the runner from the repo's Actions settings, and revoke the App
key in GitHub. Keep `/etc/arcforge/secrets/platform/age-identity.txt` until
every SOPS file is re-encrypted without this host's recipient.
