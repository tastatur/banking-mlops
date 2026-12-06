# One bucket for everything the ML system stores:
#   data/raw/<version>/         raw training data (Lab 3)
#   pipeline-runs/<run id>/     outputs of each pipeline execution (Lab 5)
resource "aws_s3_bucket" "mlops" {
  bucket = local.bucket_name

  # Lets 'terraform destroy' delete the bucket even when it still has objects.
  # Convenient for a lab, dangerous for real data.
  force_destroy = true
}

# Keep old versions of overwritten objects, so data can be recovered and traced.
resource "aws_s3_bucket_versioning" "mlops" {
  bucket = aws_s3_bucket.mlops.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "mlops" {
  bucket = aws_s3_bucket.mlops.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
