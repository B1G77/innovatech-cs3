output "server_instance_id" {
  value = aws_instance.node["server"].id
}

output "node_instance_ids" {
  value = { for k, v in aws_instance.node : k => v.id }
}
