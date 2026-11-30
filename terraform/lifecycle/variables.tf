variable "dry_run_office" {
  description = <<-EOT
    Test mode for executions the poller starts: true skips the office steps (workstation, baseline,
    quarantine, Guacamole), so the Keycloak, database and alert parts can be proven before mgmt01,
    fw01 and Guacamole exist. Set false once they do (30 November 2026: all three run).
  EOT
  type        = bool
  default     = false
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
