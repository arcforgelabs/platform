variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/ci-runner.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "Vultr label and host name. Each runner is named <label>-s<slot>-<time>."
  default     = "ci-runner-1"
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "Vultr High Performance (Intel), 8 vCPU, 16 GB, NVMe, about US$96 a month (Samuel, 15 Nov 2026, thread Cut GitHub Actions costs). The gateway plan shows the plan Vultr accepts."
  default     = "vhp-8c-16gb"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 24.04 LTS x64 (Vultr /v2/os). Sysbox 0.7.1 supports Ubuntu up to 24.04 (kernel 6.8+); 26.04 is not on its list. Exception BOX-OS-1 in docs/box-exceptions.md."
  default     = 2284
}

variable "slots" {
  type        = number
  description = "Jobs that run at the same time. Each job gets its own new container."
  default     = 4

  validation {
    condition     = var.slots >= 1 && var.slots <= 8
    error_message = "Use 1 to 8 slots."
  }
}

variable "slot_cpus" {
  type        = number
  description = "CPU limit of one job container. The sum may be more than the 8 vCPU: jobs seldom peak together."
  default     = 4
}

variable "slot_memory" {
  type        = string
  description = "Memory limit of one job container (docker run --memory)."
  default     = "6g"
}

variable "runner_version" {
  type        = string
  description = "actions/runner release in each job container. GitHub refuses a runner that is too old, so move it by pull request when GitHub asks."
  default     = "2.338.2"
}

variable "runner_sha256" {
  type        = string
  description = "SHA-256 of actions-runner-linux-x64-<runner_version>.tar.gz, from the release notes (read 15 Nov 2026) and checked against the download."
  default     = "baebf204307bac6193480852732f0aba2ae97b6c5597c244f4d5558390147c40"
}

variable "sysbox_version" {
  type        = string
  description = "Sysbox CE release: the container runtime that lets a job be root and run Docker inside its own container, with no privileged container."
  default     = "0.7.1"
}

variable "sysbox_sha256" {
  type        = string
  description = "SHA-256 of sysbox-ce_<sysbox_version>.linux_amd64.deb, from the release notes (read 15 Nov 2026) and checked against the download."
  default     = "9d6d5484f980d0a17f86c492c1262015c2afb66280bdb97215b79fde6a0261c5"
}

variable "base_image" {
  type        = string
  description = "The job image's base, by digest (Docker Hub library/ubuntu:24.04 index, read 15 Nov 2026)."
  default     = "ubuntu:24.04@sha256:2198e4c65076e9cb0b3d695219df667c0e3b0072da64ca3c2648aca17dcecaf5"
}

variable "github_org" {
  type        = string
  description = "The organization the runners join."
  default     = "arcforgelabs"
}

variable "github_repository" {
  type        = string
  description = "The only repository the runner group may serve."
  default     = "platform"
}

variable "runner_group" {
  type        = string
  description = "The organization runner group. ci-slot makes it on first run, open to github_repository only and never to a public repository, and refuses to start a runner if it is anything else."
  default     = "platform-ci"
}

variable "runner_label" {
  type        = string
  description = "The label that .github/workflows/ci.yml asks for (preflight output runner)."
  default     = "arcforge-ci"
}

variable "ci_runner_app_id" {
  type        = string
  description = "Id of the GitHub App arcforge-ci-runners (organization permission Self-hosted runners: write, nothing else). Not secret. apply/ci-runner.env sets it (place-key TF_VAR_ci_runner_app_id); empty in a plan."
  default     = ""
}

variable "ci_runner_app_key" {
  type        = string
  sensitive   = true
  description = "That App's private key, base64 of the PEM, one line. Only apply/ci-runner.env holds it (place-key TF_VAR_ci_runner_app_key); a plan runs without it. Register row ci-runner-app-key."
  default     = ""
}
