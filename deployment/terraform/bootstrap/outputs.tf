output "state_bucket" {
  description = "Goes in backend.hcl and the AWS_STATE_BUCKET repo variable."
  value       = aws_s3_bucket.tfstate.bucket
}

output "deploy_role_arn" {
  description = "Goes in the AWS_DEPLOY_ROLE_ARN repo variable."
  value       = aws_iam_role.deploy.arn
}
