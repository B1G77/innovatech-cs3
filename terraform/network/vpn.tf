# Site-to-Site VPN to the office on Fontys vSphere (fw01), and what an office VM needs to register
# with Systems Manager. Persistent like the rest of this root: a VPN costs about $0.05 per hour, and a
# new one gets new tunnel addresses and keys that fw01 would have to load again.
#
# fw01 reads its side from /innovatech/onprem/vpn-config and the two keys (the CS2 Ansible role
# office_firewall, copied to ansible/), so it needs no keys in Git or in its user data.

locals {
  office_public_ip = "145.220.75.5" # the netlab NAT that fw01's WAN address leaves through
  office_asn       = 65010          # fw01 (FRR); announces 10.10.0.0/16
}

resource "aws_vpn_gateway" "office" {
  vpc_id          = aws_vpc.main.id
  amazon_side_asn = 64512
  tags            = { Name = "innovatech-cs3-vgw" }
}

# The app subnets learn the office route (10.10.0.0/16) from BGP; the data subnets do not.
resource "aws_vpn_gateway_route_propagation" "app" {
  vpn_gateway_id = aws_vpn_gateway.office.id
  route_table_id = aws_route_table.app.id
}

resource "aws_customer_gateway" "office" {
  bgp_asn    = local.office_asn
  ip_address = local.office_public_ip
  type       = "ipsec.1"
  tags       = { Name = "innovatech-cs3-office-cgw" }
}

# AWS pre-shared keys: 8-64 letters and digits, not starting with 0.
resource "random_password" "vpn_psk" {
  count   = 2
  length  = 40
  special = false
}

locals {
  vpn_psk = [for p in random_password.vpn_psk : "k${p.result}"]
}

resource "aws_vpn_connection" "office" {
  customer_gateway_id = aws_customer_gateway.office.id
  vpn_gateway_id      = aws_vpn_gateway.office.id
  type                = "ipsec.1"
  static_routes_only  = false # BGP: a dead tunnel is routed around

  tunnel1_inside_cidr                  = "169.254.10.0/30"
  tunnel1_preshared_key                = local.vpn_psk[0]
  tunnel1_ike_versions                 = ["ikev2"]
  tunnel1_phase1_encryption_algorithms = ["AES256"]
  tunnel1_phase1_integrity_algorithms  = ["SHA2-256"]
  tunnel1_phase1_dh_group_numbers      = [14]
  tunnel1_phase2_encryption_algorithms = ["AES256"]
  tunnel1_phase2_integrity_algorithms  = ["SHA2-256"]
  tunnel1_phase2_dh_group_numbers      = [14]

  tunnel2_inside_cidr                  = "169.254.11.0/30"
  tunnel2_preshared_key                = local.vpn_psk[1]
  tunnel2_ike_versions                 = ["ikev2"]
  tunnel2_phase1_encryption_algorithms = ["AES256"]
  tunnel2_phase1_integrity_algorithms  = ["SHA2-256"]
  tunnel2_phase1_dh_group_numbers      = [14]
  tunnel2_phase2_encryption_algorithms = ["AES256"]
  tunnel2_phase2_integrity_algorithms  = ["SHA2-256"]
  tunnel2_phase2_dh_group_numbers      = [14]

  tags = { Name = "innovatech-cs3-office-vpn" }
}

resource "aws_ssm_parameter" "vpn_psk" {
  count = 2
  name  = "/innovatech/onprem/vpn-psk-${count.index + 1}"
  type  = "SecureString"
  value = local.vpn_psk[count.index]
}

# The same parameter name and fields as in CS2, so fw01's Ansible role works unchanged.
resource "aws_ssm_parameter" "vpn_config" {
  name = "/innovatech/onprem/vpn-config"
  type = "String"
  value = jsonencode({
    public_ip     = local.office_public_ip
    onprem_asn    = local.office_asn
    aws_asn       = aws_vpn_gateway.office.amazon_side_asn
    t1_outside    = aws_vpn_connection.office.tunnel1_address
    t2_outside    = aws_vpn_connection.office.tunnel2_address
    t1_cgw_inside = aws_vpn_connection.office.tunnel1_cgw_inside_address
    t2_cgw_inside = aws_vpn_connection.office.tunnel2_cgw_inside_address
    t1_aws_inside = aws_vpn_connection.office.tunnel1_vgw_inside_address
    t2_aws_inside = aws_vpn_connection.office.tunnel2_vgw_inside_address
    psk_params    = [for p in aws_ssm_parameter.vpn_psk : p.name]
  })
}

# ---------------- Office VMs as Systems Manager managed nodes (mi-...) ----------------

data "aws_caller_identity" "current" {}

resource "aws_iam_role" "office" {
  for_each = toset(["firewall", "host"])

  name = "innovatech-onprem-${each.key}-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ssm.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "office_ssm" {
  for_each   = aws_iam_role.office
  role       = each.value.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# Only fw01 may read the VPN settings and keys, plus the office host list for its DNS.
resource "aws_iam_role_policy" "firewall_vpn" {
  name = "read-vpn-settings"
  role = aws_iam_role.office["firewall"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["ssm:GetParameter"]
      Resource = [
        "arn:aws:ssm:eu-central-1:${data.aws_caller_identity.current.account_id}:parameter/innovatech/onprem/vpn-*",
        "arn:aws:ssm:eu-central-1:${data.aws_caller_identity.current.account_id}:parameter/innovatech/onprem/hosts",
      ]
    }]
  })
}
