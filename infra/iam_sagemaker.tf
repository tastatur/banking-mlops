# The role SageMaker assumes to run the pipeline, its jobs and the endpoint.
data "aws_iam_policy_document" "sagemaker_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["sagemaker.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "sagemaker_execution" {
  name               = "${var.project}-sagemaker-execution"
  assume_role_policy = data.aws_iam_policy_document.sagemaker_assume.json
}

# AWS-managed policy: start jobs, write logs, pull the AWS container images.
# It is broad on purpose, which suits a lab. Narrow it for production.
resource "aws_iam_role_policy_attachment" "sagemaker_full_access" {
  role       = aws_iam_role.sagemaker_execution.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSageMakerFullAccess"
}

# The managed policy only reaches buckets with "sagemaker" in the name,
# so access to the project bucket is granted explicitly.
data "aws_iam_policy_document" "sagemaker_bucket" {
  statement {
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.mlops.arn]
  }

  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.mlops.arn}/*"]
  }
}

resource "aws_iam_role_policy" "sagemaker_bucket" {
  name   = "project-bucket"
  role   = aws_iam_role.sagemaker_execution.id
  policy = data.aws_iam_policy_document.sagemaker_bucket.json
}
