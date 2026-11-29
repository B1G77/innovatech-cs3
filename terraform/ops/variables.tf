variable "alb_dns" {
  description = "DNS name of the per-session ALB (terraform/platform output alb_dns). scripts/deploy.sh passes it."
  type        = string
  # No ALB exists between sessions. The .invalid top-level domain never resolves (RFC 6761), so
  # CloudFront answers 502 and no request, cookie or token goes to a third party.
  default = "origin.invalid"
}

variable "alert_email" {
  description = "Address that receives the alerts and budget notices. Supplied at apply time, never stored in Git."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be an e-mail address."
  }
}

variable "monthly_budget_usd" {
  description = "Monthly cost limit of the AWS account for this case."
  type        = number
  default     = 50
}
