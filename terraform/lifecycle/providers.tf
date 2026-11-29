terraform {
  required_version = ">= 1.10"

  # Persistent root: Lambdas, state machines and schedules cost nothing while the schedules are off,
  # so scripts/destroy.sh leaves this root alone and only disables the schedules.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/lifecycle.tfstate"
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

data "terraform_remote_state" "data" {
  backend = "s3"
  config = {
    bucket  = "innovatech-tfstate-286439316079"
    key     = "cs3/data.tfstate"
    region  = "eu-central-1"
    profile = "Goncalo"
  }
}

data "aws_caller_identity" "current" {}
