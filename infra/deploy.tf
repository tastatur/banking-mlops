# Automatic deployment: model approved -> EventBridge event -> Lambda -> endpoint.

data "archive_file" "deploy_model" {
  type        = "zip"
  source_file = "${path.module}/lambda/deploy_model/handler.py"
  output_path = "${path.module}/.build/deploy_model.zip"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "deploy_lambda" {
  name               = "${var.project}-deploy-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "deploy_lambda" {
  statement {
    sid = "ManageEndpoint"
    actions = [
      "sagemaker:CreateModel",
      "sagemaker:CreateEndpointConfig",
      "sagemaker:CreateEndpoint",
      "sagemaker:UpdateEndpoint",
      "sagemaker:DescribeEndpoint",
      "sagemaker:AddTags",
    ]
    resources = [
      "arn:aws:sagemaker:${var.aws_region}:${local.account_id}:model/${local.endpoint_name}-*",
      "arn:aws:sagemaker:${var.aws_region}:${local.account_id}:endpoint-config/${local.endpoint_name}-*",
      "arn:aws:sagemaker:${var.aws_region}:${local.account_id}:endpoint/${local.endpoint_name}",
    ]
  }

  statement {
    sid       = "ReadApprovedModelVersions"
    actions   = ["sagemaker:DescribeModelPackage"]
    resources = ["arn:aws:sagemaker:${var.aws_region}:${local.account_id}:model-package/${local.model_package_group}/*"]
  }

  # The Lambda hands the execution role to SageMaker when it creates the model.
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

  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.deploy_lambda.arn}:*"]
  }
}

resource "aws_iam_role_policy" "deploy_lambda" {
  name   = "deploy-model"
  role   = aws_iam_role.deploy_lambda.id
  policy = data.aws_iam_policy_document.deploy_lambda.json
}

resource "aws_cloudwatch_log_group" "deploy_lambda" {
  name              = "/aws/lambda/${var.project}-deploy-model"
  retention_in_days = 14
}

resource "aws_lambda_function" "deploy_model" {
  function_name    = "${var.project}-deploy-model"
  role             = aws_iam_role.deploy_lambda.arn
  runtime          = "python3.13"
  handler          = "handler.handler"
  filename         = data.archive_file.deploy_model.output_path
  source_code_hash = data.archive_file.deploy_model.output_base64sha256
  timeout          = 60

  environment {
    variables = {
      ENDPOINT_NAME      = local.endpoint_name
      EXECUTION_ROLE_ARN = aws_iam_role.sagemaker_execution.arn
      ENDPOINT_TYPE      = var.endpoint_type
    }
  }

  depends_on = [aws_cloudwatch_log_group.deploy_lambda]
}

# Fires when a version in our model package group becomes Approved.
resource "aws_cloudwatch_event_rule" "model_approved" {
  name        = "${var.project}-model-approved"
  description = "A Banking77 model version was approved in the model registry"

  event_pattern = jsonencode({
    source      = ["aws.sagemaker"]
    detail-type = ["SageMaker Model Package State Change"]
    detail = {
      ModelPackageGroupName = [local.model_package_group]
      ModelApprovalStatus   = ["Approved"]
    }
  })
}

resource "aws_cloudwatch_event_target" "deploy_model" {
  rule = aws_cloudwatch_event_rule.model_approved.name
  arn  = aws_lambda_function.deploy_model.arn
}

resource "aws_lambda_permission" "eventbridge" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.deploy_model.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.model_approved.arn
}
