# These were created by hand on Dec 11, 2026 before this code existed.
# The import blocks adopt them on the first apply. They do nothing after that.
import {
  to = aws_s3_bucket.tfstate
  id = "timewise-tfstate-837124479647"
}
import {
  to = aws_s3_bucket_versioning.tfstate
  id = "timewise-tfstate-837124479647"
}
import {
  to = aws_s3_bucket_server_side_encryption_configuration.tfstate
  id = "timewise-tfstate-837124479647"
}
import {
  to = aws_s3_bucket_public_access_block.tfstate
  id = "timewise-tfstate-837124479647"
}
import {
  to = aws_s3_bucket_lifecycle_configuration.tfstate
  id = "timewise-tfstate-837124479647"
}
import {
  to = aws_budgets_budget.zero_spend
  id = "837124479647:timewise-zero-spend"
}
import {
  to = aws_budgets_budget.usage
  id = "837124479647:timewise-gross-usage"
}

# Created by hand on Dec 11, 2026 (GitHub deploy role), adopted the same way.
import {
  to = aws_iam_openid_connect_provider.github
  id = "arn:aws:iam::837124479647:oidc-provider/token.actions.githubusercontent.com"
}
import {
  to = aws_iam_role.deploy
  id = "timewise-github-deploy"
}
import {
  to = aws_iam_role_policy.deploy
  id = "timewise-github-deploy:timewise-deploy"
}
