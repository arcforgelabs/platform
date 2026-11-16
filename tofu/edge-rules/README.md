# edge-rules

Cloudflare edge rules for the zone `arcforge.au`. The first
rules protect the customer sign-in, `accounts.arcforge.au` (customer Keycloak,
`tofu/keycloak-host` in PR #171). Not applied yet.

## One owner per phase

A zone has one entry-point ruleset for each phase. This stack holds the two
entry points below, so it owns **every** custom rule and **every** rate-limit
rule in `arcforge.au`. Put a rule for another host here. Do not make one by
hand or in a second stack: the next apply removes it.

| Resource | Phase | Rules |
|---|---|---|
| `cloudflare_ruleset.custom` | `http_request_firewall_custom` | `accounts_block_master_realm`: block `/realms/master*` on the sign-in host (administrators sign in on the tailnet admin host). `accounts_block_odd_methods`: on the sign-in host, block every method except GET, HEAD, POST and OPTIONS. `accounts_challenge_sign_up`: managed challenge on `/realms/*/login-actions/registration` and `/realms/*/protocol/openid-connect/registrations` (self sign-up, `tofu/keycloak` `self_registration_enabled`); apply it before sign-up is turned on. |
| `cloudflare_ruleset.rate_limit` | `http_ratelimit` | `accounts_login_rate`: POST to `/realms/*/login-actions/*` or `/realms/*/protocol/openid-connect/token`, counted per IP in each data centre; above the limit, block. |
| `cloudflare_ruleset.redirect` | `http_request_dynamic_redirect` | `accounts_front_door_to_console`: on the sign-in host, `/`, `/realms/arcforge` and `/realms/arcforge/account` (with or without the last `/`) go to `https://platform.arcforge.au/` (302). A sign-in or reset with no app to return to then ends in the console. Deeper account pages still work. |

The defaults fit the Free plan: five custom rules, one rate-limit rule, path
only in its expression, period 10 s, block for 10 s, no regex. On Pro or
above, raise `login_rate_limit` (for example 20 in 60 s, block 600 s) and add
a second rate-limit rule. Keycloak's own lockout (5 failures, `tofu/keycloak`)
stays the main guard; these rules stop floods before they reach the box.

## Before the first apply

1. Read the zone plan and the existing entry points with the forge server's
   read token. If a custom or rate-limit entry point exists already, import it
   (`tofu import cloudflare_ruleset.custom zones/<zone_id>/<ruleset_id>`) and
   copy its rules here first, or the apply fails.
2. Apply `tofu/bootstrap` (it lists `edge-rules`, so it makes the state
   bucket).
3. Mint the stack token with `scripts/cloudflare/mint-token`: Zone WAF Write,
   Single Redirect Write (for `cloudflare_ruleset.redirect`) and Zone Read on `arcforge.au` only. It goes to the stack's env files on
   the gateway. OpenBao takes it over when that plan is approved.
4. Apply only after `accounts.arcforge.au` exists (PR #171), by Deploy record
   and Samuel's yes.

## Test

    tofu init -backend=false && tofu test

Fake provider, no credential, no network. It proves what the stack asks for,
not that Cloudflare accepts it on the zone's plan.
