# Who may reach the nodes and the database besides the nodes themselves:
# - the ALB, and only from CloudFront (the edge), on HTTP 80 to Traefik;
# - the lifecycle Lambdas, which call Keycloak and Guacamole through Traefik and write to the database.
# Both are group references, so no address range opens more than these two sources.

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_security_group" "alb" {
  name        = "innovatech-cs3-alb"
  description = "ALB: HTTP from CloudFront only"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = "innovatech-cs3-alb" }
}

resource "aws_vpc_security_group_ingress_rule" "alb_from_cloudfront" {
  security_group_id = aws_security_group.alb.id
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  description       = "HTTP from CloudFront origin-facing addresses"
}

resource "aws_vpc_security_group_egress_rule" "alb_to_nodes" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
  description                  = "to Traefik on the nodes"
}

resource "aws_security_group" "lambda" {
  name        = "innovatech-cs3-lambda"
  description = "Lifecycle Lambdas: Traefik on the nodes, the database, AWS APIs"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = "innovatech-cs3-lambda" }
}

resource "aws_vpc_security_group_egress_rule" "lambda_to_nodes" {
  security_group_id            = aws_security_group.lambda.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
  description                  = "Keycloak and Guacamole APIs through Traefik"
}

resource "aws_vpc_security_group_egress_rule" "lambda_to_db" {
  security_group_id            = aws_security_group.lambda.id
  referenced_security_group_id = aws_security_group.db.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "PostgreSQL"
}

resource "aws_vpc_security_group_egress_rule" "lambda_https" {
  security_group_id = aws_security_group.lambda.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  description       = "AWS APIs (Secrets Manager, SSM, SNS) through the NAT gateway"
}

resource "aws_vpc_security_group_ingress_rule" "nodes_http_from_alb" {
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
  description                  = "Traefik from the ALB"
}

resource "aws_vpc_security_group_ingress_rule" "nodes_http_from_lambda" {
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.lambda.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
  description                  = "Traefik from the lifecycle Lambdas"
}

resource "aws_vpc_security_group_ingress_rule" "db_from_lambda" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.lambda.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "PostgreSQL from the lifecycle Lambdas"
}

output "alb_sg_id" {
  value = aws_security_group.alb.id
}

output "lambda_sg_id" {
  value = aws_security_group.lambda.id
}
