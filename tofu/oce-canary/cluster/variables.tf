variable "subscription_id" {
  type        = string
  description = "openclaw-enterprise-prod"
  default     = "e1e33390-4112-4af3-9981-d5b81be6a3a5"
}

variable "operator_ip_ranges" {
  type        = list(string)
  description = "Who may reach the Kubernetes API from outside the cluster: prod-forge-gateway's public egress. No workstation."
  default     = ["194.195.127.214/32"]
}

variable "kubernetes_version" {
  type        = string
  description = "OCE needs 1.35 or later; its own CI tests on 1.35. AKS applies patch releases itself."
  default     = "1.35"
}

variable "control_vm_size" {
  type        = string
  description = "Trusted pool (oce-role=control): OCC, dedicated Agent gateways, cluster add-ons."
  default     = "Standard_D2as_v7"
}

variable "agents_vm_size" {
  type        = string
  description = "Agent pool (oce-role=agents): Harness and embedded Agent Pods."
  default     = "Standard_D4as_v7"
}
