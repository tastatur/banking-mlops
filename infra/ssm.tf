# Publish the resource names where the Python code can find them.
# pipelines/config.py reads this parameter, so nothing is copied by hand.
resource "aws_ssm_parameter" "config" {
  name = "/${var.project}/config"
  type = "String"

  value = jsonencode({
    bucket              = aws_s3_bucket.mlops.bucket
    execution_role_arn  = aws_iam_role.sagemaker_execution.arn
    pipeline_name       = local.pipeline_name
    model_package_group = aws_sagemaker_model_package_group.intent.model_package_group_name
    endpoint_name       = local.endpoint_name
  })
}
