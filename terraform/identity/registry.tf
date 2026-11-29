# Image registry for the portal. The pipeline pushes <git sha> and latest; the cluster pulls with
# a short-lived token that scripts/deploy.d/30-portal.sh fetches at deploy time.
resource "aws_ecr_repository" "portal" {
  name                 = "innovatech-cs3/portal"
  image_tag_mutability = "MUTABLE" # "latest" moves with every push to main
  # A session deletes nothing here, but an empty-out at the end of the case must be possible.
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "portal" {
  repository = aws_ecr_repository.portal.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 10 images (storage cost)"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}
