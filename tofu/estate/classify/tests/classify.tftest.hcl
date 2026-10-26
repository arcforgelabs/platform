# Offline: no provider, no network. Run from tofu/estate/classify:
#   tofu init -backend=false && tofu test
# The last run reads the real register.yaml, so a bad entry fails here first.

variables {
  register = {
    prod-forge-gateway = { vendor = "linode", state = "hand", risk = 1, job = "hub", path = "rebuild", issue = 150 }
    prod-old-db        = { vendor = "linode", state = "retire", risk = 4, job = "none", path = "delete", issue = 199 }
    prod-forge-openbao = { vendor = "linode", state = "code", job = "secrets", stack = "tofu/prod-forge-openbao" }
    prod-gone          = { vendor = "linode", state = "retire", risk = 9, job = "none", path = "delete", issue = 199 }
  }

  customer_labels = ["prod-acme"]
}

run "sorts_known_servers" {
  command = plan

  variables {
    live = [
      { vendor = "linode", label = "prod-old-db" },
      { vendor = "linode", label = "prod-forge-gateway" },
      { vendor = "linode", label = "prod-acme" },
      { vendor = "linode", label = "prod-forge-openbao" },
    ]
  }

  assert {
    condition     = join(",", output.in_code) == "prod-acme,prod-forge-openbao"
    error_message = "A customer file and a code entry are in code."
  }
  assert {
    condition     = join(",", output.hand_built) == "prod-forge-gateway" && join(",", output.to_retire) == "prod-old-db"
    error_message = "Hand and retire."
  }
  assert {
    condition     = join(",", [for w in output.work : w.label]) == "prod-forge-gateway,prod-old-db"
    error_message = "Work is ordered by risk, highest (1) first."
  }
  assert {
    condition     = join(",", output.gone) == "prod-gone"
    error_message = "A retire entry with no live server is gone."
  }
  assert {
    condition     = output.gate == false
    error_message = "The gate is red while a hand build is live."
  }
}

run "gate_green_when_all_in_code" {
  command = plan

  variables {
    live = [
      { vendor = "linode", label = "prod-acme" },
      { vendor = "linode", label = "prod-forge-openbao" },
    ]
  }

  assert {
    condition     = output.gate == true && length(output.work) == 0
    error_message = "Only servers in code: the gate is green."
  }
}

run "unknown_server_fails" {
  command = plan

  variables {
    live = [
      { vendor = "linode", label = "prod-acme" },
      { vendor = "vultr", label = "work-gateway" },
    ]
  }

  expect_failures = [output.unknown]
}

run "same_label_other_vendor_is_unknown" {
  command = plan

  variables {
    live = [{ vendor = "vultr", label = "prod-forge-gateway" }]
  }

  expect_failures = [output.unknown]
}

run "customer_file_over_hand_build_fails" {
  command = plan

  variables {
    customer_labels = ["prod-forge-gateway"]
    live            = []
  }

  expect_failures = [output.clash]
}

run "bad_state_refused" {
  command = plan

  variables {
    register = { x = { vendor = "linode", state = "maybe", risk = 1, job = "x", path = "x", issue = 1 } }
    live     = []
  }

  expect_failures = [var.register]
}

run "hand_needs_a_path" {
  command = plan

  variables {
    register = { x = { vendor = "linode", state = "hand", job = "x" } }
    live     = []
  }

  expect_failures = [var.register]
}

run "real_register_is_valid" {
  command = plan

  variables {
    register        = yamldecode(file("../register.yaml")).servers
    customer_labels = []
    live            = []
  }

  assert {
    condition     = length(output.unknown) == 0 && length(output.clash) == 0
    error_message = "register.yaml passes the checks."
  }
}
