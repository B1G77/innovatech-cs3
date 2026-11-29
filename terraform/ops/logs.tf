# Central log store (FR-17) with a retention period per log type (NFR-17). The groups live in this
# persistent root, so logs survive the nightly cluster destroy. The reasons for each period are in
# docs/parts/logging.md.

locals {
  log_groups = {
    containers  = 30 # application and add-on logs: enough to investigate an incident found a month later
    nodes       = 30 # k3s and SSM agent journal: same horizon as the containers they run
    "k3s-audit" = 90 # who did what in the cluster API: a security record, kept longest
    lambda      = 14 # lifecycle steps; Step Functions history and audit_log keep the durable record
  }
}

resource "aws_cloudwatch_log_group" "cs3" {
  for_each          = local.log_groups
  name              = "/innovatech-cs3/${each.key}"
  retention_in_days = each.value
}

# RDS created this group itself (enabled_cloudwatch_logs_exports in terraform/data) with no expiry.
# Imported here so the database log also has a retention period.
import {
  to = aws_cloudwatch_log_group.rds
  id = "/aws/rds/instance/innovatech-cs3/postgresql"
}

resource "aws_cloudwatch_log_group" "rds" {
  name              = "/aws/rds/instance/innovatech-cs3/postgresql"
  retention_in_days = 30
}

# ---------------- VPC flow logs: rejected traffic only ----------------
# Rejects show scans and misconfigured security groups; accepted traffic would cost far more to
# ingest and adds little for a three-node cluster.
resource "aws_cloudwatch_log_group" "flow" {
  name              = "/innovatech-cs3/vpc-flow"
  retention_in_days = 14
}

resource "aws_iam_role" "flow" {
  name = "innovatech-cs3-flow-logs"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "vpc-flow-logs.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
    }]
  })
}

resource "aws_iam_role_policy" "flow" {
  name = "write-flow-log-group"
  role = aws_iam_role.flow.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
      Resource = "${aws_cloudwatch_log_group.flow.arn}:*"
    }]
  })
}

resource "aws_flow_log" "vpc" {
  vpc_id                   = data.aws_vpc.main.id
  traffic_type             = "REJECT"
  log_destination_type     = "cloud-watch-logs"
  log_destination          = aws_cloudwatch_log_group.flow.arn
  iam_role_arn             = aws_iam_role.flow.arn
  max_aggregation_interval = 600 # the cheaper interval; rejects are reviewed, not alerted on
  tags                     = { Name = "innovatech-cs3-rejects" }
}
