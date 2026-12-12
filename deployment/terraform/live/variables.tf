variable "region" {
  type    = string
  default = "us-east-2"
}

variable "aws_profile" {
  description = "AWS CLI profile for local runs. Leave null in CI, which uses the GitHub OIDC role."
  type        = string
  default     = null
}

variable "api_origin_host" {
  description = "Host name of the Render web service, without https:// or a path. Example: timewise-api.onrender.com"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9.-]+$", var.api_origin_host))
    error_message = "Give only the host name, like timewise-api.onrender.com."
  }
}
