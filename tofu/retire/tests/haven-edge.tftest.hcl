mock_provider "cloudflare" {}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "haven_adoption_is_off_by_default" {
  command = plan

  assert {
    condition = (
      length(data.cloudflare_dns_records.haven) == 0 &&
      length(cloudflare_dns_record.haven) == 0 &&
      length(cloudflare_zero_trust_access_application.haven) == 0 &&
      length(cloudflare_zero_trust_tunnel_cloudflared.haven) == 0
    )
    error_message = "A normal retirement plan must not touch old Haven's edge."
  }
}

run "refuse_another_zone" {
  command = plan

  variables {
    haven_edge_zone_id = "0123456789abcdef0123456789abcdef"
  }

  expect_failures = [var.haven_edge_zone_id]
}
