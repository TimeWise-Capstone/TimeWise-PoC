provider "aws" {
  region  = var.region
  profile = var.aws_profile

  default_tags {
    tags = {
      project    = "timewise"
      managed_by = "terraform"
      stack      = "live"
    }
  }
}
