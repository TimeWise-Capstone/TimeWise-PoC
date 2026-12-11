terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # The state bucket already exists (it was created by hand on Dec 11, 2026 and is
  # adopted with the import blocks in imports.tf), so this stack can keep its own
  # state in it under a separate key.
  backend "s3" {}
}

provider "aws" {
  region  = var.region
  profile = var.aws_profile

  default_tags {
    tags = {
      project    = "timewise"
      managed_by = "terraform"
      stack      = "bootstrap"
    }
  }
}
