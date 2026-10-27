output "custom_ruleset_id" {
  description = "The zone's custom-rule entry point."
  value       = cloudflare_ruleset.custom.id
}

output "rate_limit_ruleset_id" {
  description = "The zone's rate-limit entry point."
  value       = cloudflare_ruleset.rate_limit.id
}
