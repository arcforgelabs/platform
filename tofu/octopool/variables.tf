variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Own SOPS state key, injected by platform-tofu."
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Use the stack's own state key (at least 32 characters)."
  }
}
variable "serve_hostname" {
  type        = bool
  default     = false
  description = "Default closed; enable only after migrated schema, credential grants and live acceptance prerequisites."
}
variable "schema_ready" {
  type        = bool
  default     = false
  description = "Deployment assertion after platform-octopool migrate main succeeds, not a migration executor."
}
variable "oauth_client_id" {
  type        = string
  default     = ""
  description = "Dedicated Arc Forge GitHub App OAuth client ID; never an upstream OpenClaw ID."
}
variable "worker_secrets" {
  type        = map(string)
  sensitive   = true
  default     = {}
  description = "Protected TF_VAR_worker_secrets JSON. No implicit grant: dedicated admin, verifier, OAuth and optional pooled identity secrets."
  validation {
    condition     = alltrue([for k, v in var.worker_secrets : contains(["OCTOPOOL_ADMIN_TOKEN", "OCTOPOOL_GITHUB_ORG_TOKEN", "GITHUB_OAUTH_CLIENT_SECRET", "OCTOPOOL_GITHUB_APP_ID", "OCTOPOOL_GITHUB_APP_PRIVATE_KEY"], k) && length(v) >= 1])
    error_message = "Only the dedicated Octopool credential contract is admitted. PATs and proxy secrets are not provisioned."
  }
}
