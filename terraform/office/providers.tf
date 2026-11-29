terraform {
  required_version = ">= 1.10"

  # Persistent root: the management VM and the Systems Manager setup of the office on Fontys vSphere.
  # Runs from the Mac only (vCenter is reachable from the Fontys network, not from AWS).
  #   source ~/.config/claude-secrets/vsphere.env && terraform -chdir=terraform/office apply
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/office.tfstate"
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
    vsphere = {
      source  = "hashicorp/vsphere"
      version = "~> 2.12"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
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

provider "vsphere" {
  # VSPHERE_SERVER, VSPHERE_USER and VSPHERE_PASSWORD come from vsphere.env (never in git).
  allow_unverified_ssl = false
}

data "aws_caller_identity" "current" {}

locals {
  account = data.aws_caller_identity.current.account_id
  region  = "eu-central-1"
}
