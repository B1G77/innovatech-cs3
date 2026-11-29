output "role_arns" {
  description = "Assume from the SSO session, e.g. a CLI profile with role_arn and source_profile = Goncalo."
  value       = { for k, r in aws_iam_role.people : k => r.arn }
}
