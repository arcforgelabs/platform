variables {
  order = {
    account_id   = "c7k2mq"
    computer_id  = "6c708600-eaca-4ab7-a5c8-c9154a657b57"
    generation   = 3
    box_id       = "b7k2mq"
    operation_id = "48c79a1d-a9f8-4982-80c1-58a25f17fc31"
    offer_id     = "team"
  }
  gateway_ssh_public_key = "ssh-ed25519 Zml4dHVyZQ=="
  tunnel_token           = "fixture"
}

run "team" {
  command = plan
  assert {
    condition     = output.machine.cpu == 2 && output.machine.memoryGiB == 8 && output.machine.systemGB == 120 && output.machine.worktreesGB == 40 && output.machine.host == "prod-gw-b7k2mq-01" && output.machine.build == "team-cloud"
    error_message = "The standard machine must match Team."
  }
  assert {
    condition     = strcontains(output.user_data, "hostname: prod-gw-b7k2mq-01") && strcontains(output.user_data, "cloudflared") && !strcontains(jsonencode(output.machine), "fixture")
    error_message = "Keep the first boot data separate from the machine."
  }
}

run "larger" {
  command = plan
  variables {
    order = {
      account_id   = "c7k2mq"
      computer_id  = "6c708600-eaca-4ab7-a5c8-c9154a657b57"
      generation   = 3
      box_id       = "b7k2mr"
      operation_id = "48c79a1d-a9f8-4982-80c1-58a25f17fc32"
      offer_id     = "team-max"
    }
  }
  assert {
    condition     = output.machine.cpu == 4 && output.machine.memoryGiB == 32 && output.machine.systemGB == 240 && output.machine.plan == "vx1-m-4c-32g-240s"
    error_message = "Team Max must stay isolated on its own disks."
  }
}

run "protect_existing_arc" {
  command = plan
  variables {
    order = {
      account_id   = "c7k2mq"
      computer_id  = "6c708600-eaca-4ab7-a5c8-c9154a657b57"
      generation   = 3
      box_id       = yamldecode(file("../../../ansible/playbooks/rehearsal-monitoring.yml"))[0].vars.customer
      operation_id = "48c79a1d-a9f8-4982-80c1-58a25f17fc32"
      offer_id     = "team-max"
    }
  }
  expect_failures = [var.order]
}
