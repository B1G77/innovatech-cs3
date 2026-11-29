output "public_url" {
  description = "The only public address of the platform."
  value       = "https://${aws_cloudfront_distribution.main.domain_name}"
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "origin_verify_header" {
  description = "Value of X-Origin-Verify; terraform/platform/alb.tf forwards only requests that carry it."
  value       = random_password.origin_verify.result
  sensitive   = true
}

output "guacamole_secret_arn" {
  value = aws_secretsmanager_secret.guacamole.arn
}

output "guacamole_db_secret_arn" {
  value = aws_secretsmanager_secret.guacamole_db.arn
}

output "log_groups" {
  value = { for k, g in aws_cloudwatch_log_group.cs3 : k => g.name }
}
