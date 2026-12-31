variable "legal_release" {
  description = "Leave empty until the database, effective date, notice and customer eligibility checks are complete. Pin the reviewed terms and use hashes joined by a dot."
  type        = string
  default     = ""
  validation {
    condition     = var.legal_release == "" || can(regex("^[a-f0-9]{64}[.][a-f0-9]{64}$", var.legal_release))
    error_message = "Use the approved terms and use hashes."
  }
}

locals {
  legal_bindings = var.legal_release == "" ? [] : [
    { type = "plain_text", name = "LEGAL_RELEASE", text = var.legal_release },
  ]
}
