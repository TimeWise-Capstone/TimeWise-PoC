terraform {
  required_version = ">= 1.10" # 1.10+ for S3 native state locking

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Values come from backend.hcl (gitignored): terraform init -backend-config=backend.hcl
  backend "s3" {}
}
