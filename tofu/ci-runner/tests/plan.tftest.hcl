# Plan-only tests with a fake Vultr provider: no provider call, no key.
mock_provider "vultr" {}

variables {
  state_passphrase = "synthetic-state-passphrase-32-characters"
}

# The gateway plan runs with plan keys only: no App id, no App key.
run "plan_without_app_key" {
  command = plan

  assert {
    condition     = vultr_instance.ci.firewall_group_id == vultr_firewall_group.ci.id
    error_message = "The box must sit behind its own firewall group."
  }
  assert {
    condition     = vultr_instance.ci.os_id == 2284 && vultr_instance.ci.enable_ipv6 == false
    error_message = "Ubuntu 24.04 (BOX-OS-1 exception) and no IPv6."
  }
  assert {
    condition     = strcontains(vultr_instance.ci.user_data, "hook input priority 0; policy drop;")
    error_message = "First boot must drop all new inbound traffic."
  }
  assert {
    condition     = strcontains(vultr_instance.ci.user_data, "systemctl, mask, --now, ssh.service")
    error_message = "First boot must mask SSH."
  }
  assert {
    condition     = strcontains(vultr_instance.ci.user_data, "--runtime\", \"sysbox-runc\"")
    error_message = "Each job must run in a Sysbox container."
  }
  assert {
    condition     = strcontains(vultr_instance.ci.user_data, "\"allows_public_repositories\": False")
    error_message = "The runner group must never serve a public repository."
  }
}

# The apply has both. A synthetic key of the right form passes.
run "apply_with_app_key" {
  command = plan

  variables {
    ci_runner_app_id  = "123456"
    ci_runner_app_key = join("", [for i in range(1000) : "QUJD"])
  }

  assert {
    condition     = vultr_instance.ci.label == "ci-runner-1"
    error_message = "The box is ci-runner-1."
  }
}

# One without the other is refused before anything is made.
run "app_id_without_key" {
  command = plan

  variables {
    ci_runner_app_id = "123456"
  }

  expect_failures = [vultr_instance.ci]
}

run "slots_bounded" {
  command = plan

  variables {
    slots = 9
  }

  expect_failures = [var.slots]
}
