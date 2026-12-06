# The model registry entry for this model. Each successful pipeline run adds a
# numbered version to this group, with status PendingManualApproval.
resource "aws_sagemaker_model_package_group" "intent" {
  model_package_group_name        = local.model_package_group
  model_package_group_description = "Banking77 intent classifier versions"
}
