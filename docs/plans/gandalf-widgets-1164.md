# Gandalf widget repair

Related: #1164. Gandalf is first. Wit waits for another window.
The real rebuild remains #117.

## Read-only baseline — 13 November 2026 UTC

The support route reached the hand-built cw81sz box with its saved host key.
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

## Routing cut (the bridge, 15 Nov 2026)

Samuel chose the bridge: Gandalf's tunnel takes its rules from code, the
gateway-edge way, and nothing logs in to the box for routing. Customer boxes
are not on the tailnet (#986), so the earlier tailnet SSH cut is gone.

1. `1184 widgets-remint SHA` gives the plan and apply keys the tunnel right.
   One device approval for four steps.
2. `1184 widgets-plan SHA` must show exactly two creates: the tunnel rules
   (`source = "cloudflare"`: gandalf.arcforge.au to 127.0.0.1:19189,
   gandalf-widgets.arcforge.au to 127.0.0.1:19190, then a 404) and the CNAME.
   The plan stops if another name in arcforge.au points to the tunnel.
3. `1184 widgets-apply SHA` with Samuel's go and the cut time told first.
   The connector on the box takes the new rules without a restart; a browser
   can reconnect once.

Before the apply, read the connector's local `/config` if a route exists. After
it, chat must still need its Access identity, and the widget name must answer.

## OpenClaw value

The sandbox already listens on 19190 (Gateway + 1, OpenClaw's default port),
so only `mcp.apps.sandboxOrigin = https://gandalf-widgets.arcforge.au` is
missing. Customer boxes have no tailnet SSH. The route for this one value is a
separate decision for Samuel, made after the routing cut passes. Use OpenClaw's
native config path, keep unrelated settings, and restart only if OpenClaw says so.
Require loopback /readyz 200 after it.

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

To go back, a reviewed change sets the rules to one catch-all to chat and
removes the CNAME in the same apply. The tunnel stays remotely managed.
Retain all credentials, customer data and encrypted state on a stop.
