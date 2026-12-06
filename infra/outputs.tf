output "bucket" {
  description = "S3 bucket for data and pipeline outputs."
  value       = aws_s3_bucket.mlops.bucket
}

output "sagemaker_execution_role_arn" {
  description = "Role that SageMaker jobs and the endpoint run as."
  value       = aws_iam_role.sagemaker_execution.arn
}

output "github_actions_role_arn" {
  description = "Set this as the AWS_ROLE_ARN variable in your GitHub repository."
  value       = aws_iam_role.github_actions.arn
}

output "pipeline_name" {
  value = local.pipeline_name
}

output "model_package_group" {
  value = aws_sagemaker_model_package_group.intent.model_package_group_name
}

output "endpoint_name" {
  value = local.endpoint_name
}

output "config_parameter" {
  description = "SSM parameter the Python code reads its configuration from."
  value       = aws_ssm_parameter.config.name
}
