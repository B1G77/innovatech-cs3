terraform {
  required_version = ">= 1.10"

  # Persistent root: holds the employee data, so scripts/destroy.sh never touches it.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/data.tfstate"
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

locals {
  network = data.terraform_remote_state.network.outputs
}

variable "multi_az" {
  description = "Off by default (cost). Switched on for the database failover test only."
  type        = bool
  default     = false
}
