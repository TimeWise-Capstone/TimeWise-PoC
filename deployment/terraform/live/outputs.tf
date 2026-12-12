output "site_url" {
  description = "Add this to Auth0: callback {url}/auth/callback, logout URL and web origin."
  value       = "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "frontend_bucket" {
  value = aws_s3_bucket.frontend.bucket
}

output "distribution_id" {
  value = aws_cloudfront_distribution.app.id
}
