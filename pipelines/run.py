"""Command line for the pipeline.

    python -m pipelines.run upsert                 create or update the pipeline
    python -m pipelines.run start --wait           start a run and wait for it
    python -m pipelines.run start -p RegularizationC=0.01 -p NgramMax=1
    python -m pipelines.run status                 show the latest run, step by step

The same commands run on your laptop and in GitHub Actions.
"""

import argparse
import json
import os
import sys
import time

import boto3

from pipelines.config import load_config

# The SDK can pre-check the execution role with IAM policy simulation. That
# needs extra IAM read permissions that neither you nor the CI role require
# otherwise. Terraform owns the role, so the check is switched off here.
os.environ.setdefault("SAGEMAKER_VALIDATE_ROLE", "false")

FINISHED = {"Succeeded", "Failed", "Stopped"}


def upsert(config: dict) -> None:
    from pipelines.pipeline import get_pipeline

    pipeline = get_pipeline(
        region=boto3.session.Session().region_name,
        role_arn=config["execution_role_arn"],
        bucket=config["bucket"],
        pipeline_name=config["pipeline_name"],
        model_package_group=config["model_package_group"],
    )
    response = pipeline.upsert(role_arn=config["execution_role_arn"])
    print(f"pipeline ready: {response['PipelineArn']}")


def start(config: dict, parameters: list, wait: bool) -> None:
    sm = boto3.client("sagemaker")
    overrides = []
    for item in parameters:
        name, _, value = item.partition("=")
        overrides.append({"Name": name, "Value": value})

    # Record which commit started the run, so a model can be traced to its code.
    commit = os.environ.get("GITHUB_SHA", "local")[:7]
    execution_arn = sm.start_pipeline_execution(
        PipelineName=config["pipeline_name"],
        PipelineExecutionDisplayName=f"commit-{commit}",
        PipelineExecutionDescription=f"Started from commit {commit}",
        PipelineParameters=overrides,
    )["PipelineExecutionArn"]
    print(f"started: {execution_arn}")

    if not wait:
        return
    while True:
        status = sm.describe_pipeline_execution(PipelineExecutionArn=execution_arn)[
            "PipelineExecutionStatus"
        ]
        print(f"  {time.strftime('%H:%M:%S')} {status}")
        if status in FINISHED:
            break
        time.sleep(30)
    show_status(config, execution_arn)
    if status != "Succeeded":
        sys.exit(1)


def show_status(config: dict, execution_arn: str = "") -> None:
    sm = boto3.client("sagemaker")
    if not execution_arn:
        runs = sm.list_pipeline_executions(
            PipelineName=config["pipeline_name"], SortOrder="Descending", MaxResults=1
        )["PipelineExecutionSummaries"]
        if not runs:
            print("no executions yet")
            return
        execution_arn = runs[0]["PipelineExecutionArn"]

    execution = sm.describe_pipeline_execution(PipelineExecutionArn=execution_arn)
    print(f"\nexecution: {execution_arn}")
    print(f"name:      {execution.get('PipelineExecutionDisplayName', '-')}")
    print(f"status:    {execution['PipelineExecutionStatus']}")
    if execution.get("FailureReason"):
        print(f"reason:    {execution['FailureReason']}")

    steps = sm.list_pipeline_execution_steps(
        PipelineExecutionArn=execution_arn, SortOrder="Ascending"
    )["PipelineExecutionSteps"]
    print("\nsteps:")
    for step in steps:
        line = f"  {step['StepName']:<16} {step['StepStatus']}"
        reason = step.get("FailureReason") or step.get("Metadata", {}).get("Fail", {}).get(
            "ErrorMessage"
        )
        if reason:
            line += f"  <- {reason}"
        print(line)

    # The evaluation step writes its metrics under the run's own S3 folder.
    execution_id = execution_arn.split("/")[-1]
    key = f"pipeline-runs/{execution_id}/evaluation/evaluation.json"
    try:
        body = boto3.client("s3").get_object(Bucket=config["bucket"], Key=key)["Body"].read()
    except Exception:
        return
    metrics = json.loads(body)["multiclass_classification_metrics"]
    print("\ntest metrics:")
    for name, metric in metrics.items():
        print(f"  {name:<12} {metric['value']:.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage the Banking77 SageMaker pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("upsert", help="create or update the pipeline definition")
    start_parser = commands.add_parser("start", help="start an execution")
    start_parser.add_argument(
        "-p", "--param", action="append", default=[], metavar="Name=Value",
        help="override a pipeline parameter, repeatable",
    )  # fmt: skip
    start_parser.add_argument("--wait", action="store_true", help="block until the run ends")
    status_parser = commands.add_parser("status", help="show the latest execution")
    status_parser.add_argument("--execution-arn", default="")
    args = parser.parse_args()

    config = load_config()
    if args.command == "upsert":
        upsert(config)
    elif args.command == "start":
        start(config, args.param, args.wait)
    else:
        show_status(config, args.execution_arn)


if __name__ == "__main__":
    main()
