# The k3s cluster: one server (control plane only) and two agents in two zones, all in private
# subnets with no public address and no SSH. Admin access is through Systems Manager only.

locals {
  k3s_version = "v1.37.2+k3s1" # stable channel of https://update.k3s.io/v1-release/channels, 18 Nov 2026
  server_ip   = "10.50.10.10"  # fixed, so the agents and the scripts know where the API is
}

# ---------------- NAT gateway: the nodes' only way out, removed with the cluster ----------------
resource "aws_eip" "nat" {
  domain = "vpc"
  tags   = { Name = "innovatech-cs3-nat" }
}

resource "aws_nat_gateway" "main" {
  allocation_id = aws_eip.nat.id
  subnet_id     = local.network.public_subnet_ids[0]
  tags          = { Name = "innovatech-cs3-nat" }
}

resource "aws_route" "app_default" {
  route_table_id         = local.network.app_route_table_id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.main.id
}

# ---------------- node identity: Systems Manager only ----------------
resource "aws_iam_role" "node" {
  name = "innovatech-cs3-node"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "node_ssm" {
  role       = aws_iam_role.node.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "node" {
  name = "innovatech-cs3-node"
  role = aws_iam_role.node.name
}

# ---------------- the cluster ----------------
resource "random_password" "k3s_token" {
  length  = 48
  special = false
}

# The join token is not put in user data (readable by anyone with ec2:DescribeInstanceAttribute):
# the nodes read it at boot from Parameter Store.
resource "aws_ssm_parameter" "k3s_token" {
  name  = "/innovatech/cs3/k3s-token"
  type  = "SecureString"
  value = random_password.k3s_token.result
}

resource "aws_iam_role_policy" "node_token" {
  name = "read-k3s-token"
  role = aws_iam_role.node.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "ssm:GetParameter", Resource = aws_ssm_parameter.k3s_token.arn }]
  })
}

locals {
  app = local.network.app_subnets
  nodes = {
    server = { role = "server", type = "t3.small", subnet = local.app[0], disk = 20, ip = local.server_ip }
    agent1 = { role = "agent", type = "t3.medium", subnet = local.app[0], disk = 30, ip = null }
    agent2 = { role = "agent", type = "t3.medium", subnet = local.app[1], disk = 30, ip = null }
  }
}

resource "aws_instance" "node" {
  for_each               = local.nodes
  ami                    = data.aws_ssm_parameter.ubuntu.value
  instance_type          = each.value.type
  subnet_id              = each.value.subnet.id
  private_ip             = each.value.ip
  vpc_security_group_ids = [local.network.nodes_sg_id]
  iam_instance_profile   = aws_iam_instance_profile.node.name

  user_data = templatefile("${path.module}/files/node.sh.tftpl", {
    role        = each.value.role
    k3s_version = local.k3s_version
    token_param = aws_ssm_parameter.k3s_token.name
    region      = "eu-central-1"
    server_ip   = local.server_ip
    zone        = each.value.subnet.az
  })
  user_data_replace_on_change = true

  root_block_device {
    volume_type = "gp3"
    volume_size = each.value.disk
    encrypted   = true
  }

  # IMDSv2 only, one hop: pods cannot reach the metadata service and borrow the node's role.
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  tags = { Name = "innovatech-cs3-${each.key}", Role = "k3s-${each.value.role}" }

  # k3s is downloaded through the NAT gateway; the token policy must exist before the first boot
  depends_on = [aws_route.app_default, aws_iam_role_policy.node_token]

  lifecycle {
    ignore_changes = [ami] # a new Ubuntu image must not replace a running node
  }
}
