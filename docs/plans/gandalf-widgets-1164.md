# Gandalf widget repair

Related: #1164. Gandalf is first. Wit waits for another window.
The real rebuild remains #117.

## Read-only baseline — 13 November 2026 UTC

The support route reached horizon-pro-dental-prod with its saved host key.
The Gateway listens on loopback 19189. The sandbox listens on loopback 19190.
The mcp.apps object has no sandbox settings.
The stock user unit owns the Gateway.
Its observed PID was 459758. This PID is not a restart target.

cloudflared.service has run since 23 October.
The installed connector is 2026.10.3.
Its command has one --url route to http://127.0.0.1:19189.
It reads the existing /etc/cloudflared/token file.
The active configuration at http://127.0.0.1:20241/config has version -1.
Its only ingress rule sends every hostname to chat.
The diagnostic endpoint reports four connections and this tunnel ID:

    6597e99e-3abb-4856-a430-f5b984eabc82

A separate provider read confirms config_src = local and status = healthy.
The data read used the admitted plan sandbox and existing read credentials.
The wider Keycloak plan failed on its unrelated token read with 401.
No apply occurred. Do not apply that probe copy.

The existing edge Access policy stays unchanged.
This repair adds no origin authentication rule.
The connector parser must accept the exact source and all three route matches.
Do not convert credentials or change tunnel management mode here.

The native config batch dry run exited zero without a write.
The two proposed values are below.
No source or provider change was active at this baseline.

## Connector contract

Cloudflare documents token-file for remotely managed tunnels.
The 2026.10.3 source passes token credentials through the common startup path.
A remote configuration can replace local ingress after connection.
The local version starts at -1.

The provider read confirms local management. Keep the existing credential path.
The play also checks the active version, exact tunnel and rules.
A remotely managed result needs a revised, reviewed provider-side fix.
Do not install local rules and assume that a parser pass proves live routing.

References:

- [Cloudflare run parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/run-parameters/)
- [Local configuration](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/configuration-file/)
- [Connector configuration owner](https://github.com/cloudflare/cloudflared/blob/2026.10.3/orchestration/orchestrator.go)
- [Connector registration](https://github.com/cloudflare/cloudflared/blob/2026.10.3/connection/control.go)

## Routing cut

Use ansible/playbooks/gandalf-widgets.yml from reviewed merged source.
Supply the existing support inventory and saved customer host key.
Set StrictHostKeyChecking=yes and ControlPath=none for the support hop.
Do not use the repository's accept-new default.
Do not open a root shell or change the gateway sudo policy.

Run a check before the live play.
The live play changes only the connector config and its service override.
It does not write OpenClaw, DNS, Access or credentials.
It restarts cloudflared once when its source files change.
This brief connector interruption can disconnect a browser.
Give Samuel the actual cut time before this step.

Apply DNS only after the connected three-rule check passes.
Do not accept a plan with a chat change, replacement, import or delete.
Use the fixed #1184 widgets-plan and widgets-apply route after its
[ordered custody/bootstrap setup](../../tofu/gateway-widgets/README.md#first-setup).
Source approval is not Samuel's live go.
Record the source, command, exact plan and result on the Deploy issue.

## OpenClaw cut

Announce the Gateway interruption time before this batch writes the configuration.
Use Gandalf's existing native support CLI as deploy:

    openclaw config set --batch-json '[{"path":"mcp.apps.sandboxOrigin","value":"https://gandalf-widgets.arcforge.au"},{"path":"mcp.apps.sandboxPort","value":19190}]' --dry-run
    openclaw config set --batch-json '[{"path":"mcp.apps.sandboxOrigin","value":"https://gandalf-widgets.arcforge.au"},{"path":"mcp.apps.sandboxPort","value":19190}]'

The batch keeps unrelated settings.
Inspect the native reload result before another activation command.
Use openclaw gateway restart only if this change still needs a process restart.
That native path drains active work before its supervisor restarts the user unit.
Do not add a second restart after a completed native config restart.

Require loopback /readyz on 19189 to return 200 with no failing checks.
Confirm that the intended browser identity reconnects.
No package update, plugin change or database operation belongs to this cut.

## Acceptance

Check https://gandalf-widgets.arcforge.au/mcp-app-sandbox without Access credentials.
Require the sandbox endpoint, not chat HTML or an Access redirect.
An initial 502 can diagnose listener startup. It is not final acceptance.
Check that the chat hostname still requires its existing Access identity.

Republish one synthetic widget in the existing Flow updates chat.
Do not read or expose customer records for this test.
Record the new ticketed frame origin and a screenshot of the rendered card.
Name the viewport and synthetic data in the evidence.
Keep #1164 open until this proof passes.

## Recovery

Keep both source-owned files and the Ansible backup references on the Deploy record.
Do not remove the catch-all while the widget DNS name exists.
That could send the public widget hostname to chat.
A rollback needs its own reviewed cut and safe routing order.
Retain all credentials, customer data and encrypted state on a stop.
