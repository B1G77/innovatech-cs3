# The public entry point: CloudFront gives HTTPS with its own *.cloudfront.net certificate, because
# the case has no domain name. The hop to the ALB is plain HTTP (Architecture Design §3.3, §11).
# Two controls close that hop to everyone but this distribution:
# - the ALB security group admits only CloudFront's origin-facing prefix list (terraform/network);
# - CloudFront adds a secret header, and the ALB forwards only requests that carry it
#   (terraform/platform/alb.tf). The prefix list alone would admit any CloudFront distribution.

resource "random_password" "origin_verify" {
  length  = 40
  special = false
}

data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

# AllViewer forwards the viewer's Host header (dxxxx.cloudfront.net). Keycloak, Grafana and
# Guacamole build redirect URLs from it; with the ALB's own host name they would send browsers to
# an address that only CloudFront may reach.
data "aws_cloudfront_origin_request_policy" "all_viewer" {
  name = "Managed-AllViewer"
}

resource "aws_cloudfront_distribution" "main" {
  enabled         = true
  comment         = "innovatech-cs3: portal, Keycloak, Guacamole, Grafana"
  price_class     = "PriceClass_100" # Europe and North America edges: the users are in the Netherlands
  http_version    = "http2and3"
  is_ipv6_enabled = true

  origin {
    origin_id   = "alb"
    domain_name = var.alb_dns

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only" # no certificate on the ALB without a domain name
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60 # Keycloak and Guacamole logins can take longer than the 30 s default
    }

    custom_header {
      name  = "X-Origin-Verify"
      value = random_password.origin_verify.result
    }
  }

  default_cache_behavior {
    target_origin_id         = "alb"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id # every page is per user
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer.id
    compress                 = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  tags = { Name = "innovatech-cs3" }
}
