"""Deploy an approved model version to the SageMaker endpoint.

EventBridge invokes this function when a model package in our group changes
to "Approved" (see infra/deploy.tf). The function creates a SageMaker Model
from the approved version, an endpoint configuration that points to it, and
then creates the endpoint, or updates it in place if it already exists.
An in-place update keeps serving the old model until the new one is healthy.
"""

import json
import os
import time

import boto3

sm = boto3.client("sagemaker")

ENDPOINT_NAME = os.environ["ENDPOINT_NAME"]
EXECUTION_ROLE_ARN = os.environ["EXECUTION_ROLE_ARN"]
ENDPOINT_TYPE = os.environ.get("ENDPOINT_TYPE", "serverless")
SERVERLESS_MEMORY_MB = int(os.environ.get("SERVERLESS_MEMORY_MB", "2048"))
SERVERLESS_MAX_CONCURRENCY = int(os.environ.get("SERVERLESS_MAX_CONCURRENCY", "1"))
INSTANCE_TYPE = os.environ.get("INSTANCE_TYPE", "ml.t2.medium")


def production_variant(model_name: str) -> dict:
    variant = {"VariantName": "AllTraffic", "ModelName": model_name}
    if ENDPOINT_TYPE == "serverless":
        # Pay per request, scale to zero when idle.
        variant["ServerlessConfig"] = {
            "MemorySizeInMB": SERVERLESS_MEMORY_MB,
            "MaxConcurrency": SERVERLESS_MAX_CONCURRENCY,
        }
    else:
        # A permanently running instance: faster responses, billed per hour.
        variant.update({"InstanceType": INSTANCE_TYPE, "InitialInstanceCount": 1})
    return variant


def endpoint_exists() -> bool:
    try:
        sm.describe_endpoint(EndpointName=ENDPOINT_NAME)
        return True
    except sm.exceptions.ClientError as error:
        # SageMaker answers "ValidationException: Could not find endpoint ...".
        if error.response["Error"]["Code"] == "ValidationException":
            return False
        raise


def handler(event, context):
    print(json.dumps(event))
    detail = event["detail"]
    package_arn = detail["ModelPackageArn"]
    if detail.get("ModelApprovalStatus") != "Approved":
        return {"skipped": "model version is not approved"}

    version = package_arn.rsplit("/", 1)[-1]
    name = f"{ENDPOINT_NAME}-v{version}-{int(time.time())}"
    tags = [{"Key": "ModelPackageArn", "Value": package_arn}]

    sm.create_model(
        ModelName=name,
        ExecutionRoleArn=EXECUTION_ROLE_ARN,
        Containers=[{"ModelPackageName": package_arn}],
        Tags=tags,
    )
    sm.create_endpoint_config(
        EndpointConfigName=name,
        ProductionVariants=[production_variant(name)],
        Tags=tags,
    )

    if endpoint_exists():
        sm.update_endpoint(EndpointName=ENDPOINT_NAME, EndpointConfigName=name)
        action = "updating"
    else:
        sm.create_endpoint(EndpointName=ENDPOINT_NAME, EndpointConfigName=name, Tags=tags)
        action = "creating"

    result = {"endpoint": ENDPOINT_NAME, "action": action, "model_version": version, "config": name}
    print(json.dumps(result))
    return result
