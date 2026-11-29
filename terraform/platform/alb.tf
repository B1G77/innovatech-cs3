# Per-session load balancer between CloudFront and Traefik. Traefik listens on port 80 of every
# node through the k3s service load balancer; the ALB sends traffic to the two agents only, because
# the server runs no workloads. Removed with the cluster by scripts/destroy.sh.

# The ops root (persistent, applied once before the first session) holds the secret header that
# CloudFront adds and the alert topic.
data "terraform_remote_state" "ops" {
  backend = "s3"
  config = {
    bucket  = "innovatech-tfstate-286439316079"
    key     = "cs3/ops.tfstate"
    region  = "eu-central-1"
    profile = "Goncalo"
  }
}

data "aws_subnet" "public" {
  id = local.network.public_subnet_ids[0]
}

locals {
  ops    = data.terraform_remote_state.ops.outputs
  agents = { for k, n in local.nodes : k => aws_instance.node[k] if n.role == "agent" }
}

resource "aws_lb" "main" {
  name                       = "innovatech-cs3"
  load_balancer_type         = "application"
  internal                   = false
  security_groups            = [local.network.alb_sg_id]
  subnets                    = local.network.public_subnet_ids
  drop_invalid_header_fields = true # a malformed header never reaches Traefik or the apps
  idle_timeout               = 300  # Guacamole keeps a desktop session open on one connection
  tags                       = { Name = "innovatech-cs3" }
}

resource "aws_lb_target_group" "traefik" {
  name        = "innovatech-cs3-traefik"
  port        = 80
  protocol    = "HTTP"
  target_type = "instance"
  vpc_id      = data.aws_subnet.public.vpc_id

  # /healthz is the portal's unauthenticated health page, reached through Traefik: a healthy target
  # means node, Traefik and portal all answer. With every target unhealthy the ALB still forwards
  # (fail open), so Keycloak and Guacamole stay usable while the portal is down.
  health_check {
    path                = "/healthz"
    matcher             = "200"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }

  deregistration_delay = 30 # sessions end quickly; the default 300 s only slows destroy.sh
}

resource "aws_lb_target_group_attachment" "agents" {
  for_each         = local.agents
  target_group_arn = aws_lb_target_group.traefik.arn
  target_id        = each.value.id
  port             = 80
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  # Only requests with CloudFront's secret header are forwarded (rule from_cloudfront).
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Forbidden"
      status_code  = "403"
    }
  }
}

# Admin consoles and metrics are internal: the ALB refuses them before they reach the cluster.
# Keycloak's admin console still needs an admin login; this rule is the outer layer.
# An ALB path condition takes at most three values, so the console paths and the metrics paths
# get one rule each.
resource "aws_lb_listener_rule" "deny_internal" {
  for_each = {
    10 = ["/auth/admin*", "/auth/realms/master*"]
    11 = ["/metrics*", "/test/metrics*", "/grafana/metrics*"]
  }
  listener_arn = aws_lb_listener.http.arn
  priority     = each.key

  action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Forbidden"
      status_code  = "403"
    }
  }

  condition {
    path_pattern {
      values = each.value
    }
  }
}

resource "aws_lb_listener_rule" "from_cloudfront" {
  listener_arn = aws_lb_listener.http.arn
  priority     = 20

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.traefik.arn
  }

  condition {
    http_header {
      http_header_name = "X-Origin-Verify"
      values           = [local.ops.origin_verify_header]
    }
  }
}

output "alb_dns" {
  value = aws_lb.main.dns_name
}
