# The network that outlives every cluster: VPC, subnets in two zones, routing, security groups.
# No NAT gateway here: it costs money per hour, so it lives in the platform root and goes away
# with the cluster. The data subnets never get an internet route.

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  vpc_cidr = "10.50.0.0/16" # CS2 uses 10.30/16 and 10.40/16 behind the same office VPN
  azs      = slice(data.aws_availability_zones.available.names, 0, 2)
  # tier => third octet of the subnet in zone a; zone b is the next number (10.50.0.0/24, 10.50.1.0/24, ...)
  tiers = { public = 0, app = 10, data = 20 }
  subnets = merge([for tier, base in local.tiers : {
    for i, az in local.azs : "${tier}-${i}" => { tier = tier, az = az, cidr = cidrsubnet(local.vpc_cidr, 8, base + i) }
  }]...)
}

resource "aws_vpc" "main" {
  cidr_block           = local.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "innovatech-cs3" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "innovatech-cs3-igw" }
}

resource "aws_subnet" "this" {
  for_each                = local.subnets
  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false # nothing gets a public address by accident, not even in public subnets
  tags                    = { Name = "innovatech-cs3-${each.key}", Tier = each.value.tier }
}

# Public: default route to the internet gateway (for the NAT gateway and, later, the load balancer).
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "innovatech-cs3-public" }
}

resource "aws_route" "public_default" {
  route_table_id         = aws_route_table.public.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.main.id
}

# App: the platform root adds 0.0.0.0/0 -> NAT gateway while a cluster exists.
resource "aws_route_table" "app" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "innovatech-cs3-app" }
}

# Data: local routes only.
resource "aws_route_table" "data" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "innovatech-cs3-data" }
}

resource "aws_route_table_association" "this" {
  for_each       = local.subnets
  subnet_id      = aws_subnet.this[each.key].id
  route_table_id = { public = aws_route_table.public.id, app = aws_route_table.app.id, data = aws_route_table.data.id }[each.value.tier]
}

# The default security group of the VPC is emptied, so nothing can use it by accident.
resource "aws_default_security_group" "default" {
  vpc_id = aws_vpc.main.id
}

# Cluster nodes: they talk to each other (k3s API, flannel VXLAN, kubelet); nothing else may reach them.
resource "aws_security_group" "nodes" {
  name        = "innovatech-cs3-nodes"
  description = "k3s nodes: node-to-node only, no inbound from outside the group"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = "innovatech-cs3-nodes" }
}

resource "aws_vpc_security_group_ingress_rule" "nodes_self" {
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "-1"
  description                  = "node to node"
}

resource "aws_vpc_security_group_egress_rule" "nodes_out" {
  security_group_id = aws_security_group.nodes.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
  description       = "images, packages, AWS APIs (through the NAT gateway)"
}

# Database: PostgreSQL from the nodes' security group only (a group reference, not an address range).
resource "aws_security_group" "db" {
  name        = "innovatech-cs3-db"
  description = "PostgreSQL from the k3s nodes only"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = "innovatech-cs3-db" }
}

resource "aws_vpc_security_group_ingress_rule" "db_from_nodes" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "PostgreSQL from k3s nodes"
}
