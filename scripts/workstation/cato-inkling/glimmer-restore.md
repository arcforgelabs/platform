# Restore the local Glimmer profile

The December 23 update keeps the original profile filename. Use it with an existing Cato workstation running OpenClaw 2026.12.4 and Ollama 0.40.25. The adjacent Inkling installer targets a different model.

## Restore settings

1. Back up the local OpenClaw configuration. Use the service account that runs Cato. Merge only the fields under `openclaw` in [the profile](glimmer-profile-2026-12-20.json). Match provider models by ID. Preserve other fields, models, existing credentials, plugins, peers and the main agent identity.
2. Keep the gateway bound to loopback. Before enabling A2A, set a fresh high-entropy `A2A_CODEX_LOCAL_TOKEN` in the service user's private `~/.openclaw/.env` with mode 0600. Keep that file outside Git. The peer uses that variable by name. Without a local coordinator, skip the A2A plugin and channel sections. Check any existing peer and agent exposure settings before merging.
3. Glimmer uses a 131,072-token context and a 32,768-token output ceiling per model call. The service-level context fallback is separate. Extra High is set on both the Glimmer model and Cato agent. The agent default also applies when switching models unless overridden. Existing sessions can keep an explicit setting.
4. Restore the two CLIs separately in the service user's PATH. The workstation used GitHub CLI 2.46.0 and Codex CLI 0.179.0 for Linux x64. Authenticate locally with `gh auth login --hostname github.com --git-protocol https --web`, `gh auth setup-git --hostname github.com` and `codex login --device-auth`. Choose only the access needed. Keep authentication files private. The coding-agent skill enables delegation. Direct Glimmer edits also work independently.
5. Run `openclaw config validate` and check `openclaw gateway health`, `openclaw skills info coding-agent`, `gh auth status` and `codex login status` locally. Confirm the desktop session shows Extra High. Verify Git access with `git ls-remote` against an authorised private checkout.

## Coordinate locally

Install the included Python 3 helper as `~/.local/bin/cato-a2a` with mode 0700. Run it as the service user. The helper reads the peer token from the private file and sends requests only to loopback. It expects one unquoted assignment on its own line. Use a stable context for each project.

```sh
printf '%s\n' 'Reply READY without using tools.' | cato-a2a send local-check
cato-a2a get TASK_ID
```

Use the returned task ID to poll. For desktop visibility, label the matching A2A session and set `sidebarRoot` to true via `sessions.patch` with its own current `expectedSessionId`. Never reuse session IDs from another machine. The profile contains no personal credentials, chat transcripts or live task identifiers.
