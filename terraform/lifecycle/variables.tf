variable "dry_run_office" {
  description = <<-EOT
    Test mode for executions the poller starts: true skips the office steps (workstation, baseline,
    quarantine, Guacamole), so the Keycloak, database and alert parts can be proven before mgmt01,
    fw01 and Guacamole exist. Set false once they do.
  EOT
  type        = bool
  default     = true
}

variable "office_instance_ids" {
  description = <<-EOT
    Managed-instance ids (mi-...) of mgmt01 and fw01. When set, the office Lambda may run commands on
    these two only. Empty: on any on-premises managed instance (never on the EC2 cluster nodes).
  EOT
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for id in var.office_instance_ids : can(regex("^mi-[0-9a-f]{17}$", id))])
    error_message = "Each id must look like mi-0123456789abcdef0."
  }
}

variable "retention_days" {
  description = "GDPR retention: offboarded records are anonymised this many days after offboarding."
  type        = number
  default     = 30
}

variable "baseline_max_minutes" {
  description = "How long onboarding waits for the security baseline before it fails (one check per minute)."
  type        = number
  default     = 45
}
