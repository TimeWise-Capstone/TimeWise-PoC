variable "region" {
  description = "Region for everything regional."
  type        = string
  default     = "us-east-2"
}

variable "aws_profile" {
  description = "AWS CLI profile for local runs (an IAM Identity Center or IAM user profile, never root)."
  type        = string
  default     = null
}

variable "alert_email" {
  description = "Where budget alerts go. Pass it in terraform.tfvars (gitignored), don't commit it."
  type        = string
}

variable "monthly_usage_limit_usd" {
  description = "Gross monthly usage (before credits) that triggers an alert. Tracks how fast the credits burn."
  type        = string
  default     = "5"
}

variable "github_repository" {
  description = "owner/name of the repo whose GitHub Actions may assume the deploy role."
  type        = string
  default     = "TimeWise-Capstone/TimeWise-PoC"
}

variable "deploy_branch" {
  description = "Only workflows running on this branch can assume the deploy role."
  type        = string
  default     = "main"
}
