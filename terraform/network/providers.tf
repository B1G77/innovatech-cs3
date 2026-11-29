terraform {
  required_version = ">= 1.10"

  # Persistent root: never destroyed by scripts/destroy.sh. Same state bucket as CS1 and CS2, own key.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/network.tfstate"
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
