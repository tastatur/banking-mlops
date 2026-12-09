# Lets GitHub Actions call AWS without any stored access keys.
#
# GitHub signs a short-lived token for each workflow run (OpenID Connect).
# AWS trusts that token only if it comes from your repository's main branch,
# and exchanges it for temporary credentials of the role below.

resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 0 : 1

  url = "https://token.actions.githubusercontent.com"
}

locals {
  github_owner = split("/", var.github_repository)[0]
  github_repo  = split("/", var.github_repository)[1]

  github_oidc_provider_arn = (
    var.create_github_oidc_provider
    ? aws_iam_openid_connect_provider.github[0].arn
    : data.aws_iam_openid_connect_provider.github[0].arn
  )
}

data "aws_iam_policy_document" "github_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Only workflow runs on the main branch of your repository may use the role.
    # GitHub writes the "sub" claim in one of two formats:
    #   repositories created before 15 July 2026:  repo:OWNER/REPO:ref:refs/heads/main
    #   repositories created after that date:      repo:OWNER@OWNER_ID/REPO@REPO_ID:ref:refs/heads/main
    # Both are accepted here. "@" cannot occur in GitHub names, so the wildcard
    # only ever stands for the numeric ids.
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${local.github_owner}/${local.github_repo}:ref:refs/heads/master",
        "repo:${local.github_owner}@*/${local.github_repo}@*:ref:refs/heads/master",
      ]
    }
  }
}

resource "aws_iam_role" "github_actions" {
  name               = "${var.project}-github-actions"
  assume_role_policy = data.aws_iam_policy_document.github_assume.json
}

# Exactly what the pipeline workflow needs, and nothing else.
data "aws_iam_policy_document" "github_actions" {
  statement {
    sid       = "ReadProjectConfig"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.config.arn]
  }

  # The SageMaker SDK uploads the step scripts when it builds the pipeline.
  statement {
    sid       = "FindBucket"
    actions   = ["s3:ListAllMyBuckets"]
    resources = ["*"]
  }

  statement {
    sid       = "ListBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.mlops.arn]
  }

  statement {
    sid       = "UploadCodeAndReadResults"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.mlops.arn}/*"]
  }

  statement {
    sid = "ManagePipeline"
    actions = [
      "sagemaker:CreatePipeline",
      "sagemaker:UpdatePipeline",
      "sagemaker:DescribePipeline",
      "sagemaker:StartPipelineExecution",
      "sagemaker:DescribePipelineExecution",
      "sagemaker:ListPipelineExecutions",
      "sagemaker:ListPipelineExecutionSteps",
      "sagemaker:AddTags",
      "sagemaker:ListTags",
    ]
    resources = [
      "arn:aws:sagemaker:${var.aws_region}:${local.account_id}:pipeline/${local.pipeline_name}",
      "arn:aws:sagemaker:${var.aws_region}:${local.account_id}:pipeline/${local.pipeline_name}/execution/*",
    ]
  }

  # The pipeline runs as the SageMaker execution role, so CI must be allowed
  # to hand that role to SageMaker, and only to SageMaker.
  statement {
    sid       = "PassExecutionRole"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.sagemaker_execution.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["sagemaker.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "github_actions" {
  name   = "run-pipeline"
  role   = aws_iam_role.github_actions.id
  policy = data.aws_iam_policy_document.github_actions.json
}
