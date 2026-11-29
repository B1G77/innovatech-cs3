terraform {
  required_version = ">= 1.10"

  # Persistent root: IAM roles for people (Architecture Design §5.1). Free, kept between sessions.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/iam.tfstate"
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

data "aws_caller_identity" "current" {}
