output "public_subnet_ids" {
  value = [for i in range(2) : aws_subnet.this["public-${i}"].id]
}

output "app_subnets" {
  description = "App subnets in zone order, with their zone (the k3s nodes need both)."
  value       = [for i in range(2) : { id = aws_subnet.this["app-${i}"].id, az = aws_subnet.this["app-${i}"].availability_zone, cidr = aws_subnet.this["app-${i}"].cidr_block }]
}

output "data_subnet_ids" {
  value = [for i in range(2) : aws_subnet.this["data-${i}"].id]
}

output "app_route_table_id" {
  value = aws_route_table.app.id
}

output "nodes_sg_id" {
  value = aws_security_group.nodes.id
}

output "db_sg_id" {
  value = aws_security_group.db.id
}
