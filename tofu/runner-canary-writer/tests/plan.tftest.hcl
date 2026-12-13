mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "1000001" }
  }
}

mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "tskey-auth-synthetic-test" }
  }
}

variables {
  state_passphrase               = "test-passphrase-that-is-long-enough-000"
  linode_token                   = "test"
  writer_operator_ssh_public_key = format("%s@%s AAAATESTKEY", "sk-ssh-ed25519", "openssh.com")
}

run "writer_footprint" {
  command = plan

  assert {
    condition     = output.writer_hostname == "arcforge-runner-canary-writer"
    error_message = "The canary writer keeps its own host identity."
  }
}

run "refuse_software_operator_key" {
  command = plan

  variables {
    writer_operator_ssh_public_key = "ssh-ed25519 AAAATESTKEY"
  }

  expect_failures = [var.writer_operator_ssh_public_key]
}
