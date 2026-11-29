output "identity_secret_arn" {
  value = aws_secretsmanager_secret.identity.arn
}

output "portal_repository_url" {
  value = aws_ecr_repository.portal.repository_url
}

output "pipeline_role_arn" {
  value = aws_iam_role.pipeline.arn
}
