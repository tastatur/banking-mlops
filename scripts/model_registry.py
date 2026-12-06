"""Look at the model registry and approve or reject a model version.

    python -m scripts.model_registry list
    python -m scripts.model_registry approve            # newest pending version
    python -m scripts.model_registry approve --version 2
    python -m scripts.model_registry reject --version 2

Approving a version is the human decision in this project. The status change
emits an EventBridge event, and that event triggers the deployment Lambda.
"""

import argparse
import json

import boto3

from pipelines.config import load_config


def list_versions(sm, group: str) -> list:
    return sm.list_model_packages(
        ModelPackageGroupName=group, SortBy="CreationTime", SortOrder="Descending"
    )["ModelPackageSummaryList"]


def accuracy_of(sm, s3, arn: str) -> str:
    """Read the accuracy that the pipeline attached to this version."""
    package = sm.describe_model_package(ModelPackageName=arn)
    try:
        uri = package["ModelMetrics"]["ModelQuality"]["Statistics"]["S3Uri"]
        bucket, _, key = uri.replace("s3://", "").partition("/")
        report = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
        return f"{report['multiclass_classification_metrics']['accuracy']['value']:.4f}"
    except Exception:
        return "-"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["list", "approve", "reject"])
    parser.add_argument("--version", type=int, help="model package version number")
    parser.add_argument("--note", default="", help="reason, stored with the version")
    args = parser.parse_args()

    config = load_config()
    sm = boto3.client("sagemaker")
    s3 = boto3.client("s3")
    versions = list_versions(sm, config["model_package_group"])

    if args.action == "list":
        print(f"{'version':<8} {'status':<22} {'accuracy':<9} {'created':<17} arn")
        for v in versions:
            print(
                f"{v['ModelPackageVersion']:<8} {v['ModelApprovalStatus']:<22} "
                f"{accuracy_of(sm, s3, v['ModelPackageArn']):<9} "
                f"{v['CreationTime']:%Y-%m-%d %H:%M}  {v['ModelPackageArn']}"
            )
        return

    if args.version is not None:
        matches = [v for v in versions if v["ModelPackageVersion"] == args.version]
    else:
        matches = [v for v in versions if v["ModelApprovalStatus"] == "PendingManualApproval"]
    if not matches:
        raise SystemExit("No matching model version. Run 'list' to see what exists.")
    target = matches[0]

    status = "Approved" if args.action == "approve" else "Rejected"
    sm.update_model_package(
        ModelPackageArn=target["ModelPackageArn"],
        ModelApprovalStatus=status,
        ApprovalDescription=args.note or f"{status} from the command line",
    )
    print(f"version {target['ModelPackageVersion']} is now {status}")
    if status == "Approved":
        print(f"deployment to endpoint '{config['endpoint_name']}' starts within a minute")


if __name__ == "__main__":
    main()
