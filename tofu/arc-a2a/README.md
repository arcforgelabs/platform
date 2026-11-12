# Arc A2A stack

One narrow door from Claude threads to Arc, the OpenClaw agent on Haven
(platform#529). Samuel chose this path on 2 November 2026: stock OpenClaw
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
| `cloudflare_zero_trust_access_policy.xero_callback`, `..._application.xero_callback` | `team.arcforge.au/xero/oauth/callback` bypasses Access, for Haven's own Xero app (platform#1051). Xero's browser redirect has no Access session. The Xero plugin's route accepts only a state from a pending `xero auth login` on Haven, and the code is useless without that login's PKCE verifier. |

The main Access app for `team.arcforge.au` and Haven itself are hand-built
and owned by Cloud claws (#127). When Haven moves onto a customer file, the
customer file replaces this stack, and this stack is destroyed in the same
cutover.

## Haven settings (stock keys only)

Haven's owner sets these keys with `openclaw config`, under a Deploy record,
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

## Order (Deploy record)

1. Check Haven's OpenClaw version has the A2A channel (read only).
2. `tofu/bootstrap` apply: makes the bucket `arcforge-platform-tfstate-arc-a2a`.
3. `platform-tofu new-state-key tofu/arc-a2a`.
4. Mint the plan and apply tokens (below), with `--ttl 90d` and the gateway's addresses only.
5. Plan it on the gateway: `sudo -n platform-tofu plan tofu/arc-a2a`.
6. Apply. Then check from the gateway: `/a2a/v1` without the service token gets the Access refusal, and `/` with the service token still gets the Access login.
7. Haven's owner sets the keys above and restarts the Gateway.
8. Samuel adds the Claude-side network secret (below).
9. A new Claude thread sends one harmless task and one `/status` task. Proof: a reply, and `TASK_STATE_REJECTED` for the slash command. The thread records both on #529.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/arc-a2a.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Read, Access Service Tokens Read. `AWS_*`: Item Read on `arcforge-platform-tfstate-arc-a2a` only. |
| `apply/arc-a2a.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Write, Access Service Tokens Write. `AWS_*`: Item Write on the state bucket only. |

The peer token and the service token come from the stack's outputs with
`output -raw` on the gateway. They go to two places only:

- Haven's Gateway environment, as `A2A_CLAUDE_TOKEN`.
- The Claude cloud environment, as a Network secret for `team.arcforge.au`
  (Project settings, Cloud environment, Network secrets): the headers
  `Authorization: Bearer <peer_token>`, `CF-Access-Client-Id` and
  `CF-Access-Client-Secret`. The proxy adds them; Claude never sees a value.
  Samuel makes this entry. How the values reach his screen without chat is
  decided at that step of the Deploy record. Not checked yet: that one
  Network secret can carry three headers for one host.

## Rotate

`tofu apply -replace` on the token, then update both places above. The
service token lasts 90 days; the secret register alert in Grafana warns
before it ends (`docs/secrets/README.md`, Alerts).
