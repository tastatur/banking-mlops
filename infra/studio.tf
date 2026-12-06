# Optional: SageMaker Studio, a web UI that shows the pipeline graph, each
# run, and the model registry. Enable with enable_studio = true.
# The domain itself is free. It needs the default VPC of the region.

data "aws_vpc" "default" {
  count   = var.enable_studio ? 1 : 0
  default = true
}

data "aws_subnets" "default" {
  count = var.enable_studio ? 1 : 0

  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default[0].id]
  }
}

resource "aws_sagemaker_domain" "studio" {
  count = var.enable_studio ? 1 : 0

  domain_name = var.project
  auth_mode   = "IAM"
  vpc_id      = data.aws_vpc.default[0].id
  subnet_ids  = data.aws_subnets.default[0].ids

  default_user_settings {
    execution_role = aws_iam_role.sagemaker_execution.arn
  }

  # Remove the domain's file system on destroy, so nothing is left behind.
  retention_policy {
    home_efs_file_system = "Delete"
  }
}

resource "aws_sagemaker_user_profile" "learner" {
  count = var.enable_studio ? 1 : 0

  domain_id         = aws_sagemaker_domain.studio[0].id
  user_profile_name = "learner"
}
