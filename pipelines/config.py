"""Read the project configuration that Terraform published.

Terraform writes one JSON document to SSM Parameter Store (see infra/ssm.tf).
Every script and the CI workflow read it from there, so resource names are
defined once, in Terraform, and never copied by hand.
"""

import json
import os

import boto3

DEFAULT_PARAMETER = "/banking77-mlops/config"


def load_config(parameter_name: str = "") -> dict:
    """Return the config dict: bucket, role ARN, pipeline name, and so on."""
    name = parameter_name or os.environ.get("MLOPS_CONFIG_PARAMETER", DEFAULT_PARAMETER)
    ssm = boto3.client("ssm")
    try:
        value = ssm.get_parameter(Name=name)["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound as error:
        raise SystemExit(
            f"SSM parameter {name} not found in region {ssm.meta.region_name}. "
            "Run 'terraform apply' in infra/ first and check AWS_REGION."
        ) from error
    return json.loads(value)
