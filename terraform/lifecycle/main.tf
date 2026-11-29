# Lifecycle Lambdas. One code package (lambdas/build.sh), six functions, and one IAM role per
# function that allows only what that function calls (Architecture Design §5.1, workflow roles).
# All run in the app subnets with the "lambda" security group: Traefik on the nodes (Keycloak,
# Guacamole), PostgreSQL, and AWS APIs through the NAT gateway. Without a session (no NAT, database
# stopped) the schedules are off, so nothing runs and nothing is billed.

locals {
  account = data.aws_caller_identity.current.account_id
  network = data.terraform_remote_state.network.outputs
  prefix  = "innovatech-cs3-lifecycle"
  package = "${path.module}/../../lambdas/.build/lifecycle.zip"

  # Log group owned by the ops root (Dara); retention is set there.
  log_group = "/innovatech-cs3/lambda"

  # The server node's fixed address; Traefik routes /auth and /desktop (shared contract).
  internal_url = "http://10.50.10.10"

  secret_arn = {
    identity    = "arn:aws:secretsmanager:eu-central-1:${local.account}:secret:innovatech-cs3/identity-??????"
    guacamole   = "arn:aws:secretsmanager:eu-central-1:${local.account}:secret:innovatech-cs3/guacamole-??????"
    workstation = "arn:aws:secretsmanager:eu-central-1:${local.account}:secret:innovatech-cs3/workstation/ws-*"
    initial_pw  = "arn:aws:secretsmanager:eu-central-1:${local.account}:secret:innovatech-cs3/initial-password/*"
  }

  db_env = {
    DB_HOST         = data.terraform_remote_state.data.outputs.db_endpoint
    DB_NAME         = data.terraform_remote_state.data.outputs.db_name
    IDENTITY_SECRET = "innovatech-cs3/identity"
  }

  # handler, timeout, extra environment and the policy statements of each function.
  functions = {
    poller = {
      handler = "lifecycle.poller.handler"
      timeout = 60
      env = merge(local.db_env, {
        ONBOARD_ARN    = "arn:aws:states:eu-central-1:${local.account}:stateMachine:innovatech-cs3-onboard"
        OFFBOARD_ARN   = "arn:aws:states:eu-central-1:${local.account}:stateMachine:innovatech-cs3-offboard"
        DRY_RUN_OFFICE = tostring(var.dry_run_office)
      })
      statements = [
        { Action = "secretsmanager:GetSecretValue", Resource = local.secret_arn.identity },
        { Action = "states:StartExecution", Resource = [
          "arn:aws:states:eu-central-1:${local.account}:stateMachine:innovatech-cs3-onboard",
          "arn:aws:states:eu-central-1:${local.account}:stateMachine:innovatech-cs3-offboard",
        ] },
      ]
    }
    record = {
      handler    = "lifecycle.record.handler"
      timeout    = 30
      env        = local.db_env
      statements = [{ Action = "secretsmanager:GetSecretValue", Resource = local.secret_arn.identity }]
    }
    keycloak = {
      handler = "lifecycle.keycloak.handler"
      timeout = 60
      env     = merge(local.db_env, { KEYCLOAK_URL = "${local.internal_url}/auth" })
      statements = [
        { Action = "secretsmanager:GetSecretValue", Resource = local.secret_arn.identity },
        # Writes and deletes the first-login password; it never needs to read one back.
        { Action = ["secretsmanager:CreateSecret", "secretsmanager:PutSecretValue", "secretsmanager:DeleteSecret"],
        Resource = local.secret_arn.initial_pw },
      ]
    }
    office = {
      handler = "lifecycle.office.handler"
      timeout = 60
      env     = { MGMT01_PARAM = "/innovatech/onprem/mgmt01-id", FW01_PARAM = "/innovatech/onprem/fw01-id" }
      statements = [
        { Action = "ssm:GetParameter", Resource = [
          "arn:aws:ssm:eu-central-1:${local.account}:parameter/innovatech/onprem/mgmt01-id",
          "arn:aws:ssm:eu-central-1:${local.account}:parameter/innovatech/onprem/fw01-id",
        ] },
        # SendCommand needs both the document and the target. Managed instances (mi-) are the
        # on-premises machines; the EC2 cluster nodes are "instance/" ARNs and stay out of reach.
        # The ids of mgmt01 and fw01 are read from SSM parameters at run time, so no id is fixed here.
        { Action = "ssm:SendCommand", Resource = [
          "arn:aws:ssm:eu-central-1::document/AWS-RunShellScript",
          "arn:aws:ssm:eu-central-1:${local.account}:managed-instance/mi-*",
        ] },
        # Read-only status calls; GetCommandInvocation has no resource-level permissions.
        { Action = "ssm:GetCommandInvocation", Resource = "*" },
        { Action = "ssm:DescribeInstanceAssociationsStatus", Resource = "arn:aws:ssm:eu-central-1:${local.account}:managed-instance/*" },
        { Action = "secretsmanager:GetSecretValue", Resource = local.secret_arn.workstation },
      ]
    }
    guacamole = {
      handler = "lifecycle.guacamole.handler"
      timeout = 60
      env = merge(local.db_env, {
        GUACAMOLE_URL    = "${local.internal_url}/desktop"
        GUACAMOLE_SECRET = "innovatech-cs3/guacamole"
      })
      statements = [{ Action = "secretsmanager:GetSecretValue", Resource = [
        local.secret_arn.identity, local.secret_arn.guacamole, local.secret_arn.workstation,
      ] }]
    }
    anonymise = {
      handler = "lifecycle.anonymise.handler"
      timeout = 300
      env = merge(local.db_env, {
        KEYCLOAK_URL   = "${local.internal_url}/auth"
        RETENTION_DAYS = tostring(var.retention_days)
      })
      statements = [{ Action = "secretsmanager:GetSecretValue", Resource = local.secret_arn.identity }]
    }
  }
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
  }
}

resource "aws_iam_role" "fn" {
  for_each           = local.functions
  name               = "${local.prefix}-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "fn" {
  for_each = local.functions
  name     = "least-privilege"
  role     = aws_iam_role.fn[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [for s in each.value.statements : merge({ Effect = "Allow" }, s)],
      [
        # Writing its own log lines; the group itself belongs to the ops root.
        {
          Effect   = "Allow"
          Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
          Resource = "arn:aws:logs:eu-central-1:${local.account}:log-group:${local.log_group}:*"
        },
        # A Lambda in a VPC needs a network interface in the subnet. Lambda makes these EC2 calls
        # with the function's role; they do not support resource-level permissions.
        {
          Effect = "Allow"
          Action = ["ec2:CreateNetworkInterface", "ec2:DescribeNetworkInterfaces", "ec2:DescribeSubnets",
          "ec2:DeleteNetworkInterface", "ec2:AssignPrivateIpAddresses", "ec2:UnassignPrivateIpAddresses"]
          Resource = "*"
        },
      ]
    )
  })
}

resource "aws_lambda_function" "fn" {
  for_each         = local.functions
  function_name    = "${local.prefix}-${each.key}"
  role             = aws_iam_role.fn[each.key].arn
  filename         = local.package
  source_code_hash = filebase64sha256(local.package)
  handler          = each.value.handler
  runtime          = "python3.14"
  architectures    = ["arm64"]
  memory_size      = 256
  timeout          = each.value.timeout

  environment {
    variables = each.value.env
  }

  vpc_config {
    subnet_ids         = [for s in local.network.app_subnets : s.id]
    security_group_ids = [local.network.lambda_sg_id]
  }

  logging_config {
    log_format = "JSON"
    log_group  = local.log_group
  }

  # The ENI permissions must exist before Lambda checks them at create time.
  depends_on = [aws_iam_role_policy.fn]
}
