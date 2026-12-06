data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id

  # S3 bucket names are global, so the account id and region make it unique.
  bucket_name         = "${var.project}-${local.account_id}-${var.aws_region}"
  pipeline_name       = "${var.project}-training"
  model_package_group = "${var.project}-intent-classifier"
  endpoint_name       = "${var.project}-endpoint"
}
