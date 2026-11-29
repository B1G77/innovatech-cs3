# The two state machines and the two schedules.
# Execution history (90 days) is the workflow's own trace; X-Ray stays off (cost, nothing to add).

locals {
  workflow_fns = ["record", "keycloak", "office", "guacamole"]
  topic_arn    = "arn:aws:sns:eu-central-1:${local.account}:innovatech-cs3-alerts" # ops root (Dara)

  asl_vars = {
    record               = aws_lambda_function.fn["record"].arn
    keycloak             = aws_lambda_function.fn["keycloak"].arn
    office               = aws_lambda_function.fn["office"].arn
    guacamole            = aws_lambda_function.fn["guacamole"].arn
    topic                = local.topic_arn
    baseline_max_minutes = var.baseline_max_minutes
  }
}

data "aws_iam_policy_document" "sfn_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
  }
}

resource "aws_iam_role" "sfn" {
  name               = "${local.prefix}-workflow"
  assume_role_policy = data.aws_iam_policy_document.sfn_trust.json
}

# The workflow may call its four step Lambdas and publish to the alert topic. Nothing else.
resource "aws_iam_role_policy" "sfn" {
  name = "least-privilege"
  role = aws_iam_role.sfn.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = flatten([for f in local.workflow_fns : [aws_lambda_function.fn[f].arn, "${aws_lambda_function.fn[f].arn}:*"]])
      },
      { Effect = "Allow", Action = "sns:Publish", Resource = local.topic_arn },
    ]
  })
}

resource "aws_sfn_state_machine" "flow" {
  for_each   = toset(["onboard", "offboard"])
  name       = "innovatech-cs3-${each.key}"
  role_arn   = aws_iam_role.sfn.arn
  type       = "STANDARD" # exactly-once steps and a visible execution graph per employee
  definition = jsonencode(yamldecode(templatefile("${path.module}/asl/${each.key}.yaml", local.asl_vars)))

  tracing_configuration {
    enabled = false
  }
}

# Schedules start DISABLED. scripts/deploy.d/60-lifecycle.sh enables them for a session and
# scripts/destroy.d/60-lifecycle.sh disables them again, so Terraform ignores the state afterwards.
locals {
  schedules = {
    poller    = { expression = "rate(1 minute)", what = "Starts workflows for employees in onboarding or offboarding" }
    anonymise = { expression = "cron(0 6 * * ? *)", what = "Anonymises offboarded employees after the retention period (GDPR)" }
  }
}

resource "aws_cloudwatch_event_rule" "schedule" {
  for_each            = local.schedules
  name                = "${local.prefix}-${each.key}"
  description         = each.value.what
  schedule_expression = each.value.expression
  state               = "DISABLED"

  lifecycle {
    ignore_changes = [state]
  }
}

resource "aws_cloudwatch_event_target" "schedule" {
  for_each = local.schedules
  rule     = aws_cloudwatch_event_rule.schedule[each.key].name
  arn      = aws_lambda_function.fn[each.key].arn
}

resource "aws_lambda_permission" "schedule" {
  for_each      = local.schedules
  statement_id  = "events-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.fn[each.key].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule[each.key].arn
}
