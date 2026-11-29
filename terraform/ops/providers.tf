terraform {
  required_version = ">= 1.10"

  # Persistent root: the public URL, the logs and the alerts must outlive every cluster session,
  # so scripts/destroy.sh never touches it. Only the CloudFront origin changes per session.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/ops.tfstate"
    region       = "eu-central-1"
    profile      = "Goncalo"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region  = "eu-central-1"
  profile = "Goncalo"

  default_tags {
    tags = {
      Project   = "innovatech"
      Case      = "cs3"
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}

# The network root has no vpc_id output; the VPC carries a unique Name tag.
data "aws_vpc" "main" {
  tags = { Name = "innovatech-cs3" }
}

locals {
  account = data.aws_caller_identity.current.account_id
  region  = "eu-central-1"
}
