# IAM roles for people (Architecture Design §5.1, FR-16): roles per job, no personal access keys.
# The sandbox gives every student one IAM Identity Center (SSO) role, so the three roles trust that
# SSO session: a person signs in through SSO (with the MFA of the Fontys login) and then assumes the
# role of the job at hand. IAM cannot see that MFA in a role chain (aws:MultiFactorAuthPresent is not
# set on SSO sessions), so MFA is enforced at the SSO sign-in, not in these trust policies.
# The pipeline role (GitHub OIDC) lives in terraform/identity.

locals {
  account = data.aws_caller_identity.current.account_id

  # Only SSO roles of this account; no IAM user or other role can assume the people roles.
  sso_role_pattern = "arn:aws:iam::${local.account}:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_*"

  roles = {
    platform-admin = {
      what     = "IT admin: manages the CS3 platform"
      managed  = ["arn:aws:iam::aws:policy/PowerUserAccess"]
      policies = { iam-for-cs3 = data.aws_iam_policy_document.admin_iam.json }
    }
    developer = {
      what    = "Platform developer: reads the platform, opens the tunnel to the k3s API"
      managed = ["arn:aws:iam::aws:policy/ReadOnlyAccess"]
      policies = {
        no-data-reads = data.aws_iam_policy_document.no_data_reads.json
        k3s-tunnel    = data.aws_iam_policy_document.k3s_tunnel.json
      }
    }
    read-only = {
      what     = "Auditor or teacher: reads configuration, not data"
      managed  = ["arn:aws:iam::aws:policy/ReadOnlyAccess"]
      policies = { no-data-reads = data.aws_iam_policy_document.no_data_reads.json }
    }
  }

  role_policies = merge([for role, r in local.roles : { for name, doc in r.policies : "${role}/${name}" => { role = role, name = name, doc = doc } }]...)
  role_managed  = merge([for role, r in local.roles : { for arn in r.managed : "${role}/${basename(arn)}" => { role = role, arn = arn } }]...)
}

data "aws_iam_policy_document" "trust_sso" {
  statement {
    actions = ["sts:AssumeRole", "sts:SetSourceIdentity"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.account}:root"]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:PrincipalArn"
      values   = [local.sso_role_pattern]
    }
  }
}

resource "aws_iam_role" "people" {
  for_each             = local.roles
  name                 = "innovatech-cs3-${each.key}"
  description          = each.value.what
  assume_role_policy   = data.aws_iam_policy_document.trust_sso.json
  max_session_duration = 3600 # one hour, then assume again
}

resource "aws_iam_role_policy_attachment" "people" {
  for_each   = local.role_managed
  role       = aws_iam_role.people[each.value.role].name
  policy_arn = each.value.arn
}

resource "aws_iam_role_policy" "people" {
  for_each = local.role_policies
  name     = each.value.name
  role     = aws_iam_role.people[each.value.role].id
  policy   = each.value.doc
}

# PowerUserAccess excludes IAM. Terraform for CS3 must still create its own roles, so the admin may
# manage IAM only for names that start with innovatech- (and pass those roles to services).
data "aws_iam_policy_document" "admin_iam" {
  statement {
    actions = ["iam:*"]
    resources = [
      "arn:aws:iam::${local.account}:role/innovatech-*",
      "arn:aws:iam::${local.account}:policy/innovatech-*",
      "arn:aws:iam::${local.account}:instance-profile/innovatech-*",
      "arn:aws:iam::${local.account}:oidc-provider/token.actions.githubusercontent.com",
    ]
  }
  statement {
    actions   = ["iam:Get*", "iam:List*"]
    resources = ["*"]
  }
}

# ReadOnlyAccess also reads data: S3 objects (the Terraform state holds generated secrets) and SSM
# parameter values (the k3s join token). Readers see configuration, never these values.
data "aws_iam_policy_document" "no_data_reads" {
  statement {
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["arn:aws:s3:::innovatech-tfstate-${local.account}/*"]
  }
  statement {
    effect    = "Deny"
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath", "ssm:GetParameterHistory"]
    resources = ["arn:aws:ssm:*:${local.account}:parameter/innovatech/*"]
  }
  statement {
    effect    = "Deny"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["*"]
  }
}

# The cluster API has no public endpoint (§5.2): a port forward through Session Manager to the k3s
# server is the only way in. This allows that one document on that one node, and nothing else:
# no shell session, no Run Command. Kubernetes RBAC then decides what the developer's certificate may do.
data "aws_iam_policy_document" "k3s_tunnel" {
  statement {
    actions   = ["ssm:StartSession"]
    resources = ["arn:aws:ec2:eu-central-1:${local.account}:instance/*"]
    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/Role"
      values   = ["k3s-server"]
    }
    # Without this check, a session without a document name would start the default shell.
    condition {
      test     = "BoolIfExists"
      variable = "ssm:SessionDocumentAccessCheck"
      values   = ["true"]
    }
  }
  statement {
    actions   = ["ssm:StartSession"]
    resources = ["arn:aws:ssm:eu-central-1::document/AWS-StartPortForwardingSession"]
  }
  statement {
    actions   = ["ssm:TerminateSession", "ssm:ResumeSession"]
    resources = ["arn:aws:ssm:eu-central-1:${local.account}:session/*"]
    condition {
      test     = "StringLike"
      variable = "ssm:resourceTag/aws:ssmmessages:session-id"
      values   = ["$${aws:userid}"]
    }
  }
}
