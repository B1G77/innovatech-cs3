output "state_machine_arns" {
  value = { for k, m in aws_sfn_state_machine.flow : k => m.arn }
}

output "schedule_rules" {
  description = "EventBridge rules that the deploy and destroy hooks enable and disable."
  value       = { for k, r in aws_cloudwatch_event_rule.schedule : k => r.name }
}

output "function_names" {
  value = { for k, f in aws_lambda_function.fn : k => f.function_name }
}
