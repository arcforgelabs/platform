# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/edge-rules:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Cloudflare accepts it on the
# zone's plan.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "accounts_rules" {
  command = plan

  assert {
    condition     = cloudflare_ruleset.custom.phase == "http_request_firewall_custom" && cloudflare_ruleset.custom.kind == "zone" && cloudflare_ruleset.custom.zone_id == "0123456789abcdef0123456789abcdef"
    error_message = "The custom rules are the zone's custom-rule entry point."
  }

  assert {
    condition     = length(cloudflare_ruleset.custom.rules) <= 5
    error_message = "The Free plan allows five custom rules."
  }

  assert {
    condition     = alltrue([for r in cloudflare_ruleset.custom.rules : strcontains(r.expression, "http.host eq \"accounts.arcforge.au\"")])
    error_message = "Every custom rule is scoped to the sign-in host, so no other host in the zone changes."
  }

  assert {
    condition     = one([for r in cloudflare_ruleset.custom.rules : r if r.ref == "accounts_block_master_realm"]).action == "block" && strcontains(one([for r in cloudflare_ruleset.custom.rules : r if r.ref == "accounts_block_master_realm"]).expression, "starts_with(http.request.uri.path, \"/realms/master\")")
    error_message = "The master (admin) realm is blocked on the public address."
  }

  assert {
    condition = one([for r in cloudflare_ruleset.custom.rules :
      r.enabled && r.action == "block" && alltrue([for m in ["\"GET\"", "\"HEAD\"", "\"POST\"", "\"OPTIONS\""] : strcontains(r.expression, m)])
      if r.ref == "accounts_block_odd_methods"
    ])
    error_message = "The odd-methods rule is on, blocks, and lets only GET, HEAD, POST and OPTIONS pass on the sign-in host."
  }

  assert {
    condition = one([for r in cloudflare_ruleset.custom.rules :
      r.enabled && r.action == "managed_challenge" && alltrue([for p in ["/realms/*/login-actions/registration", "/realms/*/protocol/openid-connect/registrations"] : strcontains(r.expression, p)]) && !strcontains(r.expression, "http.request.method")
      if r.ref == "accounts_challenge_sign_up"
    ])
    error_message = "The sign-up form and its direct link get a managed challenge, for every method."
  }

  assert {
    condition     = alltrue([for r in cloudflare_ruleset.custom.rules : !strcontains(r.expression, " matches ")])
    error_message = "No regex: the Free plan has no matches operator."
  }
}

run "login_rate_limit_fits_free_plan" {
  command = plan

  assert {
    condition     = cloudflare_ruleset.rate_limit.phase == "http_ratelimit" && length(cloudflare_ruleset.rate_limit.rules) == 1
    error_message = "One rate-limit rule: the Free plan allows one."
  }

  assert {
    condition     = cloudflare_ruleset.rate_limit.rules[0].ratelimit.characteristics == tolist(["cf.colo.id", "ip.src"])
    error_message = "Counted per IP in each data centre, the only Free plan choice."
  }

  assert {
    condition     = cloudflare_ruleset.rate_limit.rules[0].ratelimit.period == 10 && cloudflare_ruleset.rate_limit.rules[0].ratelimit.mitigation_timeout == 10 && cloudflare_ruleset.rate_limit.rules[0].ratelimit.requests_per_period == 10
    error_message = "Default: 10 requests in 10 s, then a 10 s block."
  }

  assert {
    condition     = cloudflare_ruleset.rate_limit.rules[0].action == "block"
    error_message = "Block, because a challenge action needs a zero timeout on Free and Pro."
  }

  assert {
    condition     = alltrue([for p in ["/realms/*/login-actions/*", "/realms/*/protocol/openid-connect/token"] : strcontains(cloudflare_ruleset.rate_limit.rules[0].expression, p)])
    error_message = "The rule covers the sign-in form and the token endpoint."
  }

  assert {
    condition     = !strcontains(cloudflare_ruleset.rate_limit.rules[0].expression, "http.host")
    error_message = "No host field: the Free plan allows only the path in a rate-limit expression."
  }
}

run "pro_plan_values" {
  command = plan

  variables {
    login_rate_limit = {
      requests_per_period = 20
      period              = 60
      mitigation_timeout  = 600
    }
  }

  assert {
    condition     = cloudflare_ruleset.rate_limit.rules[0].ratelimit.period == 60 && cloudflare_ruleset.rate_limit.rules[0].ratelimit.mitigation_timeout == 600
    error_message = "Longer period and block pass through on a bigger plan."
  }
}

run "bad_period_is_refused" {
  command = plan

  variables {
    login_rate_limit = {
      requests_per_period = 10
      period              = 30
      mitigation_timeout  = 10
    }
  }

  expect_failures = [var.login_rate_limit]
}

run "url_as_host_is_refused" {
  command = plan

  variables {
    accounts_hostname = "https://accounts.arcforge.au"
  }

  expect_failures = [var.accounts_hostname]
}

run "accounts_front_door_goes_to_console" {
  command = plan

  assert {
    condition     = cloudflare_ruleset.redirect.phase == "http_request_dynamic_redirect" && length(cloudflare_ruleset.redirect.rules) == 1
    error_message = "One single-redirect rule for the accounts front door."
  }

  assert {
    condition     = cloudflare_ruleset.redirect.rules[0].action_parameters.from_value.target_url.value == "https://platform.arcforge.au/" && cloudflare_ruleset.redirect.rules[0].action_parameters.from_value.status_code == 302
    error_message = "The accounts front door goes to the console with a 302."
  }

  assert {
    condition     = !strcontains(cloudflare_ruleset.redirect.rules[0].expression, "login-actions") && !strcontains(cloudflare_ruleset.redirect.rules[0].expression, "openid-connect")
    error_message = "The redirect never touches the sign-in, reset or token paths."
  }
}
