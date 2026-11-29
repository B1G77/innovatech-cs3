# One alert channel (SNS e-mail) for CloudWatch alarms, the budget and the lifecycle workflows
# (FR-18, FR-19, NFR-15). Messages carry no personal data, so the topic uses no customer key.
# Alarms on the per-session ALB live with the ALB (terraform/platform/observability.tf).

resource "aws_sns_topic" "alerts" {
  name = "innovatech-cs3-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email" # AWS sends a confirmation mail; alerts flow only after it is confirmed
  endpoint  = var.alert_email
}

# The default topic policy admits this account only. AWS Budgets publishes as a service principal,
# so it needs its own statement; the source-account condition stops other accounts' budgets.
resource "aws_sns_topic_policy" "alerts" {
  arn = aws_sns_topic.alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AccountUse"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${local.account}:root" }
        Action    = ["SNS:Publish", "SNS:Subscribe", "SNS:GetTopicAttributes", "SNS:ListSubscriptionsByTopic"]
        Resource  = aws_sns_topic.alerts.arn
      },
      {
        Sid       = "ServicePublish"
        Effect    = "Allow"
        Principal = { Service = ["budgets.amazonaws.com", "cloudwatch.amazonaws.com"] }
        Action    = "SNS:Publish"
        Resource  = aws_sns_topic.alerts.arn
        Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
      },
    ]
  })
}

# ---------------- cost (P3-11, P3-12) ----------------
# Account-wide, without a tag filter: a linked account in the Fontys organisation cannot activate
# cost-allocation tags (ce:ListCostAllocationTags is denied), so a filter on Case=cs3 would count
# nothing. The account serves this case only, so the total is the case's cost.
resource "aws_budgets_budget" "monthly" {
  name         = "innovatech-cs3-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [50, 80, 100]
    content {
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.value
      threshold_type            = "PERCENTAGE"
      notification_type         = "ACTUAL"
      subscriber_sns_topic_arns = [aws_sns_topic.alerts.arn]
    }
  }

  # Warns before the money is spent: AWS forecasts the month's end from the spend so far.
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "FORECASTED"
    subscriber_sns_topic_arns = [aws_sns_topic.alerts.arn]
  }

  depends_on = [aws_sns_topic_policy.alerts]
}

# ---------------- alarms on the persistent services ----------------
locals {
  alarm_defaults = {
    alarm_actions = [aws_sns_topic.alerts.arn]
    ok_actions    = [aws_sns_topic.alerts.arn]
  }
  state_machines = ["innovatech-cs3-onboard", "innovatech-cs3-offboard"]
}

resource "aws_cloudwatch_metric_alarm" "rds_cpu" {
  alarm_name          = "innovatech-cs3-rds-cpu"
  alarm_description   = "Database CPU above 80 % for 15 minutes"
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  dimensions          = { DBInstanceIdentifier = "innovatech-cs3" }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 3
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching" # the database is stopped between sessions
  alarm_actions       = local.alarm_defaults.alarm_actions
  ok_actions          = local.alarm_defaults.ok_actions
}

resource "aws_cloudwatch_metric_alarm" "rds_storage" {
  alarm_name          = "innovatech-cs3-rds-free-storage"
  alarm_description   = "Less than 2 GB free on the 20 GB database volume"
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  dimensions          = { DBInstanceIdentifier = "innovatech-cs3" }
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 2 * 1024 * 1024 * 1024
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_defaults.alarm_actions
  ok_actions          = local.alarm_defaults.ok_actions
}

# No dimension: the sum over every Lambda function in the account. The account holds only this
# case's lifecycle functions, and an alarm per function would have to follow every rename.
resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "innovatech-cs3-lambda-errors"
  alarm_description   = "A lifecycle Lambda function failed"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_defaults.alarm_actions
  ok_actions          = local.alarm_defaults.ok_actions
}

resource "aws_cloudwatch_metric_alarm" "workflow_failed" {
  for_each            = toset(local.state_machines)
  alarm_name          = "${each.key}-failed"
  alarm_description   = "An execution of ${each.key} failed, timed out or was aborted"
  namespace           = "AWS/States"
  metric_name         = "ExecutionsFailed"
  dimensions          = { StateMachineArn = "arn:aws:states:${local.region}:${local.account}:stateMachine:${each.key}" }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_defaults.alarm_actions
}
