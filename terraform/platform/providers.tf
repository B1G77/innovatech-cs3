terraform {
  required_version = ">= 1.10"

  # Daily root: created by scripts/deploy.sh, destroyed by scripts/destroy.sh after every session.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/platform.tfstate"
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

data "terraform_remote_state" "network" {
  backend = "s3"
  config = {
    bucket  = "innovatech-tfstate-286439316079"
    key     = "cs3/network.tfstate"
    region  = "eu-central-1"
    profile = "Goncalo"
  }
}

# Canonical's current Ubuntu 24.04 image; it ships with the SSM agent.
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

locals {
  network = data.terraform_remote_state.network.outputs
}
