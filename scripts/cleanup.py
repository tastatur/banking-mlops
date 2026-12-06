"""Delete everything the lab created outside Terraform.

    python -m scripts.cleanup            # show what would be deleted
    python -m scripts.cleanup --yes      # delete it

The pipeline, the model versions, the endpoint and its models are created by
the pipeline and the deployment Lambda, not by Terraform. Run this first, then
'terraform destroy' in infra/.
"""

import argparse

import boto3

from pipelines.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--yes", action="store_true", help="actually delete")
    args = parser.parse_args()

    config = load_config()
    sm = boto3.client("sagemaker")
    endpoint = config["endpoint_name"]
    actions = []

    try:
        sm.describe_endpoint(EndpointName=endpoint)
        actions.append((f"endpoint {endpoint}", lambda: sm.delete_endpoint(EndpointName=endpoint)))
    except sm.exceptions.ClientError:
        pass

    # Endpoint configs and models are named <endpoint>-v<version>-<timestamp>.
    for page in sm.get_paginator("list_endpoint_configs").paginate(NameContains=endpoint):
        for item in page["EndpointConfigs"]:
            name = item["EndpointConfigName"]
            actions.append(
                (
                    f"endpoint config {name}",
                    lambda n=name: sm.delete_endpoint_config(EndpointConfigName=n),
                )
            )
    for page in sm.get_paginator("list_models").paginate(NameContains=endpoint):
        for item in page["Models"]:
            name = item["ModelName"]
            actions.append((f"model {name}", lambda n=name: sm.delete_model(ModelName=n)))

    group = config["model_package_group"]
    for page in sm.get_paginator("list_model_packages").paginate(ModelPackageGroupName=group):
        for item in page["ModelPackageSummaryList"]:
            arn = item["ModelPackageArn"]
            actions.append(
                (
                    f"model version {item['ModelPackageVersion']}",
                    lambda a=arn: sm.delete_model_package(ModelPackageName=a),
                )
            )

    pipeline = config["pipeline_name"]
    try:
        sm.describe_pipeline(PipelineName=pipeline)
        actions.append((f"pipeline {pipeline}", lambda: sm.delete_pipeline(PipelineName=pipeline)))
    except sm.exceptions.ClientError:
        pass

    if not actions:
        print("nothing to delete")
        return
    for label, delete in actions:
        if args.yes:
            delete()
            print(f"deleted {label}")
        else:
            print(f"would delete {label}")
    if not args.yes:
        print("\nrun again with --yes to delete")
    else:
        print("\nnow run 'terraform destroy' in infra/ to remove the rest")


if __name__ == "__main__":
    main()
