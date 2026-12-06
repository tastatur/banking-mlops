"""The deployment Lambda creates the endpoint first, then updates it."""

import importlib.util
import os
from pathlib import Path

import boto3
from moto import mock_aws

HANDLER = Path(__file__).resolve().parents[1] / "infra" / "lambda" / "deploy_model" / "handler.py"
GROUP = "test-group"


def load_handler():
    os.environ.update(
        ENDPOINT_NAME="test-endpoint",
        EXECUTION_ROLE_ARN="arn:aws:iam::123456789012:role/test-role",
        ENDPOINT_TYPE="serverless",
    )
    spec = importlib.util.spec_from_file_location("deploy_handler", HANDLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def approved_event(arn):
    return {"detail": {"ModelPackageArn": arn, "ModelApprovalStatus": "Approved"}}


@mock_aws
def test_create_then_update(monkeypatch):
    sm = boto3.client("sagemaker")
    sm.create_model_package_group(ModelPackageGroupName=GROUP)
    arns = [
        sm.create_model_package(
            ModelPackageGroupName=GROUP,
            InferenceSpecification={
                "Containers": [{"Image": "123456789012.dkr.ecr.eu-central-1.amazonaws.com/img:1"}],
                "SupportedContentTypes": ["application/json"],
                "SupportedResponseMIMETypes": ["application/json"],
            },
        )["ModelPackageArn"]
        for _ in range(2)
    ]
    handler = load_handler()

    first = handler.handler(approved_event(arns[0]), None)
    assert first["action"] == "creating"
    assert first["model_version"] == "1"

    # The fake AWS has no UpdateEndpoint, so record the call instead.
    updates = []
    monkeypatch.setattr(handler.sm, "update_endpoint", lambda **kwargs: updates.append(kwargs))

    second = handler.handler(approved_event(arns[1]), None)
    assert second["action"] == "updating"
    assert updates == [{"EndpointName": "test-endpoint", "EndpointConfigName": second["config"]}]

    config = sm.describe_endpoint_config(EndpointConfigName=second["config"])
    assert "ServerlessConfig" in config["ProductionVariants"][0]


@mock_aws
def test_ignores_unapproved_versions():
    handler = load_handler()
    event = {"detail": {"ModelPackageArn": "arn:x/1", "ModelApprovalStatus": "Rejected"}}
    assert "skipped" in handler.handler(event, None)
