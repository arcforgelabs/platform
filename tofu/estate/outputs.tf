output "gate" {
  description = "True when every live server is in code (platform#199)."
  value       = module.classify.gate
}

output "work" {
  description = "Hand builds and deletes still live, highest risk first."
  value       = module.classify.work
}

output "hand_built" {
  value = module.classify.hand_built
}

output "to_retire" {
  value = module.classify.to_retire
}

output "in_code" {
  value = module.classify.in_code
}

output "gone" {
  description = "Register entries with no live server. Delete them from register.yaml."
  value       = module.classify.gone
}
