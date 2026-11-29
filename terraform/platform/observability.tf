# Fluent Bit runs with hostNetwork on every node, so it reaches the instance metadata service
# (hop limit 1 keeps ordinary pods out) and writes with the node role. The role may write to the
# three cluster log groups only: it cannot create groups, change retention or read any log.

data "aws_caller_identity" "current" {}

locals {
  node_log_groups = [for g in ["containers", "nodes", "k3s-audit"] :
  "arn:aws:logs:eu-central-1:${data.aws_caller_identity.current.account_id}:log-group:/innovatech-cs3/${g}"]
}

resource "aws_iam_role_policy" "node_logs" {
  name = "write-cluster-logs"
  role = aws_iam_role.node.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
      Resource = concat(local.node_log_groups, [for g in local.node_log_groups : "${g}:*"])
    }]
  })
}

# ---------------- alarms on the per-session ALB ----------------
# The ALB's metric dimension changes with every new ALB, so these alarms are created and removed
# with it. They publish to the topic of the ops root.
locals {
  alb_alarms = {
    unhealthy = {
      description = "An agent node failed the /healthz check through Traefik for 3 minutes"
      metric      = "UnHealthyHostCount", statistic = "Maximum", threshold = 0, periods = 3, period = 60
      dimensions  = { LoadBalancer = aws_lb.main.arn_suffix, TargetGroup = aws_lb_target_group.traefik.arn_suffix }
    }
    elb_5xx = {
      description = "The ALB itself answered more than 10 errors (5xx) in 5 minutes: no healthy target or a timeout"
      metric      = "HTTPCode_ELB_5XX_Count", statistic = "Sum", threshold = 10, periods = 1, period = 300
      dimensions  = { LoadBalancer = aws_lb.main.arn_suffix }
    }
    target_5xx = {
      description = "The applications answered more than 10 errors (5xx) in 5 minutes"
      metric      = "HTTPCode_Target_5XX_Count", statistic = "Sum", threshold = 10, periods = 1, period = 300
      dimensions  = { LoadBalancer = aws_lb.main.arn_suffix }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "alb" {
  for_each            = local.alb_alarms
  alarm_name          = "innovatech-cs3-alb-${each.key}"
  alarm_description   = each.value.description
  namespace           = "AWS/ApplicationELB"
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = each.value.periods
  threshold           = each.value.threshold
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [local.ops.alerts_topic_arn]
  ok_actions          = [local.ops.alerts_topic_arn]
}
