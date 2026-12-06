variable "aws_region" {
  description = "AWS region for every resource in the lab."
  type        = string
  default     = "eu-central-1"
}

variable "project" {
  description = "Prefix for resource names."
  type        = string
  default     = "banking77-mlops"
}

variable "github_repository" {
  description = "GitHub repository allowed to run the pipeline, as owner/name."
  type        = string

  validation {
    condition     = can(regex("^[^/]+/[^/]+$", var.github_repository))
    error_message = "Use the form owner/name, for example octocat/banking77-mlops."
  }
}

variable "create_github_oidc_provider" {
  description = "Set to false if your AWS account already has the GitHub OIDC provider (an account can hold only one)."
  type        = bool
  default     = true
}

variable "endpoint_type" {
  description = "serverless (pay per request) or realtime (an instance that runs all the time)."
  type        = string
  default     = "serverless"

  validation {
    condition     = contains(["serverless", "realtime"], var.endpoint_type)
    error_message = "endpoint_type must be serverless or realtime."
  }
}

variable "enable_studio" {
  description = "Create a SageMaker Studio domain to see pipelines and the model registry in a web UI. Needs a default VPC."
  type        = bool
  default     = false
}
