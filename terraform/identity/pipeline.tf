# GitHub Actions authenticates with OIDC: no AWS access key is stored in GitHub (§5.1 "pipeline").
# The role can push to the portal repository and do nothing else.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  # AWS validates GitHub's certificate against its own trust store; the thumbprint is required by
  # the API but no longer used for this provider.
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]
}

data "aws_iam_policy_document" "pipeline_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Only workflow runs on main of this one repository: CI pushes images from main only, so
    # branches, pull requests and forks get no AWS access at all.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "pipeline" {
  name                 = "innovatech-cs3-pipeline"
  description          = "GitHub Actions (OIDC): push portal images to ECR, nothing else."
  assume_role_policy   = data.aws_iam_policy_document.pipeline_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "pipeline_push" {
  # GetAuthorizationToken has no resource-level permissions in IAM.
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = [aws_ecr_repository.portal.arn]
  }
}

resource "aws_iam_role_policy" "pipeline_push" {
  name   = "push-portal-image"
  role   = aws_iam_role.pipeline.id
  policy = data.aws_iam_policy_document.pipeline_push.json
}
