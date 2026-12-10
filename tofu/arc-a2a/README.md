# Arc A2A stack

The new source retires the Access applications on the old Haven hostname.
Use the [Haven edge cleanup](../retire/README.md#old-haven-edge) for any live
operation. The setup notes below preserve the original integration history.

One narrow door from Claude threads to Arc, the OpenClaw agent on Haven.
Samuel chose this path on 2 November 2026: stock OpenClaw
configuration and our standard tooling only.

```text
Claude thread (Claude cloud)
  -> Claude cloud network proxy: adds the Access headers and the bearer token
  -> Access app "Arc A2A" on team.arcforge.au/a2a/v1 (non_identity: one service token)
  -> Haven Gateway: stock channels.a2a, peer "claude" (bearer token)
  -> Arc answers in the task; the outcome goes on the platform issue
```

Stock upstream only:

- OpenClaw's bundled A2A channel, `docs/channels/a2a.md` in openclaw/openclaw.
  A peer sends tasks, not commands: a message that starts with `/` is
  rejected, and a peer cannot resolve an approval. Each peer and context
  gets its own session.
- Upstream's advice for a machine client behind Access: a service token
  (`docs/gateway/cloudflare-access.md`, step 4).

| Resource | What it is |
|---|---|
| `random_password.peer_token` | The A2A bearer token for peer `claude`. It lives in this stack's encrypted state, so only reviewed code is planned with this stack's keys. |
| `cloudflare_zero_trust_access_service_token.peer` | The one service token the peer sends. It lasts 90 days. |
| `cloudflare_zero_trust_access_policy.peer`, `..._application.a2a` | `team.arcforge.au/a2a/v1` lets in only that service token. A path app wins over the host's main app for that path only. Every other path, the Agent Card included, stays behind the main app. |
| `cloudflare_zero_trust_access_policy.xero_callback`, `..._application.xero_callback` | `team.arcforge.au/xero/oauth/callback` bypasses Access, for Haven's own Xero app. Xero's browser redirect has no Access session. The Xero plugin's route accepts only a state from a pending `xero auth login` on Haven, and the code is useless without that login's PKCE verifier. |

The main Access app for `team.arcforge.au` and Haven itself are hand-built
and owned by Cloud claws (#127). When Haven moves onto a customer file, the
customer file replaces this stack, and this stack is destroyed in the same
cutover.

## Haven settings (stock keys only)

Haven's owner sets these keys with `openclaw config`, under a journal,
then restarts the Gateway. The token goes into the Gateway environment as
upstream shows; it never goes into a config file, chat or git.

```json5
{
  channels: {
    a2a: {
      enabled: true,
      advertisedUrl: "https://team.arcforge.au",
      exposeAgents: ["<Arc's agent id>"],
      peers: {
        claude: { token: "${A2A_CLAUDE_TOKEN}" },
      },
    },
  },
}
```

No `url` and no `outboundToken`: Claude has no inbound address, so Arc
never calls Claude. Arc-started work stays on GitHub issues. Upstream
defaults stay: 30 requests a minute, a 120 s reply wait.

## Order (journal)

Journal #531. State on 13 November 2026:

| Step | State |
|---|---|
| 1. Check Haven's OpenClaw version has the A2A channel (read only) | Done: 2026.10.9 has it; agent ids `arc`, `roboforge`. |
| 2. `tofu/bootstrap` apply: bucket `arcforge-platform-tfstate-arc-a2a` | Done. |
| 3. `platform-tofu new-state-key tofu/arc-a2a` | Done (#534). |
| 4. Mint the plan and apply tokens (below), `--ttl 90d`, gateway addresses only | Done; they end 2027-01-31. |
| 5. Plan on the gateway | Done. |
| 6. Apply, then the Access checks | Done: 4 added; `/a2a/v1` without the token gets 403, `/` still gets the Access login. |
| 7. The peer token reaches Haven | Done through OpenBao (#592): `secret/arc/a2a`, read by Arc's Agent token. |
| 8. Samuel adds the Claude-side network secret | Done (#592) for the environment named there. |
| 9. Haven's owner sets the keys above (`exposeAgents: ["arc"]`, token from `secret/arc/a2a`) and restarts the Gateway | Open. |
| 10. A new Claude thread sends one harmless task and one `/status` task. Proof: a reply, and `TASK_STATE_REJECTED` for the slash command. The thread records both on #531 | Open. A Claude cloud environment without the network secret gets 403 at `/a2a/v1`; the proof thread must run in the environment that has it. |

## Many threads, many Arc sessions

Each A2A peer and context gets its own Arc session (stock behaviour). So each
Claude thread that sends a task gets its own Arc session, and these sessions
work at the same time. For gateway work, a thread sends a task such as "start
`<fixed command>` for Deploy #N at SHA, post the job id on #N". Arc starts it
with `job-start` and answers with the job id; any later task (from this
thread or another) can ask for `job-read <id> <offset>`
([detached jobs](../../docs/gateway-operator-route.md#detached-jobs-and-live-output-1170)).
The door gives no approval: a peer cannot resolve an approval, and the Deploy
record and Samuel's order still come first.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/arc-a2a.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Read, Access Service Tokens Read. `AWS_*`: Item Read on `arcforge-platform-tfstate-arc-a2a` only. |
| `apply/arc-a2a.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Write, Access Service Tokens Write. `AWS_*`: Item Write on the state bucket only. |

The peer token and the service token come from the stack's outputs. An
operator cannot read a sensitive output (`platform-tofu tofu` is root only);
the `platform-openbao arc-keys` job writes them where they go (#592). They go
to two places only:

- Haven's Gateway environment, as `A2A_CLAUDE_TOKEN`.
- The Claude cloud environment, as a Network secret for `team.arcforge.au`
  (Project settings, Cloud environment, Network secrets): the headers
  `Authorization: Bearer <peer_token>`, `CF-Access-Client-Id` and
  `CF-Access-Client-Secret`. The proxy adds them; Claude never sees a value.
  Samuel makes this entry. How the values reach his screen without chat is
  decided at that step of the journal. Not checked yet: that one
  Network secret can carry three headers for one host.

## Rotate

`tofu apply -replace` on the token, then update both places above. The
service token lasts 90 days; the secret register alert in Grafana warns
before it ends (`docs/secrets/README.md`, Alerts).
