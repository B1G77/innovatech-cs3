terraform {
  required_version = ">= 1.10"

  # Persistent root: the secrets, the image registry and the pipeline role must outlive every
  # cluster session, so scripts/destroy.sh never touches it.
  backend "s3" {
    bucket       = "innovatech-tfstate-286439316079"
    key          = "cs3/identity.tfstate"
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
      version = "~> 3.7"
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

variable "github_repo" {
  # GitHub sends the immutable subject format for this repository (owner and repository with their
  # numeric ids: gh api repos/B1G77/innovatech-cs3/actions/oidc/customization/sub). A renamed or
  # re-created repository with the same name gets a new id, so it cannot assume the role.
  description = "The only GitHub repository whose workflows may assume the pipeline role, as it appears in the OIDC subject."
  type        = string
  default     = "B1G77@144018828/innovatech-cs3@1463347351"
}
