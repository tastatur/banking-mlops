"""Build the pipeline against a fake AWS and check its shape.

This catches most mistakes in pipelines/pipeline.py in seconds, before any
SageMaker job is started.
"""

import json

import boto3
from moto import mock_aws

BUCKET = "test-bucket"


@mock_aws
def test_pipeline_definition():
    boto3.client("s3").create_bucket(
        Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"}
    )
    from pipelines.pipeline import get_pipeline

    pipeline = get_pipeline(
        region="eu-central-1",
        role_arn="arn:aws:iam::123456789012:role/test-role",
        bucket=BUCKET,
        pipeline_name="test-pipeline",
        model_package_group="test-group",
    )
    definition = json.loads(pipeline.definition())

    steps = {step["Name"]: step for step in definition["Steps"]}
    assert list(steps) == ["Preprocess", "Train", "Evaluate", "QualityGate"]

    parameters = {p["Name"]: p.get("DefaultValue") for p in definition["Parameters"]}
    assert parameters["AccuracyThreshold"] == 0.85
    assert parameters["ModelApprovalStatus"] == "PendingManualApproval"
    assert parameters["InputDataUri"] == f"s3://{BUCKET}/data/raw/v1"

    gate = steps["QualityGate"]["Arguments"]
    assert [s["Name"] for s in gate["IfSteps"]] == ["RegisterModel"]
    assert [s["Name"] for s in gate["ElseSteps"]] == ["AccuracyTooLow"]

    # The registered model must tell the serving container where inference.py is.
    container = gate["IfSteps"][0]["Arguments"]["InferenceSpecification"]["Containers"][0]
    assert container["Environment"]["SAGEMAKER_PROGRAM"] == "inference.py"
    assert container["Environment"]["SAGEMAKER_SUBMIT_DIRECTORY"] == "/opt/ml/model/code"
