"""Send a customer message to the deployed endpoint.

python -m scripts.invoke_endpoint "I lost my card, what should I do?"
python -m scripts.invoke_endpoint --status      # is the endpoint ready?
"""

import argparse
import json

import boto3

from pipelines.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("text", nargs="?", default="I am still waiting on my card")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--status", action="store_true", help="only print the endpoint status")
    args = parser.parse_args()

    endpoint = load_config()["endpoint_name"]

    if args.status:
        sm = boto3.client("sagemaker")
        try:
            description = sm.describe_endpoint(EndpointName=endpoint)
        except sm.exceptions.ClientError:
            print(f"endpoint '{endpoint}' does not exist yet")
            return
        print(f"{endpoint}: {description['EndpointStatus']}")
        print(f"config:  {description['EndpointConfigName']}")
        if description.get("FailureReason"):
            print(f"reason:  {description['FailureReason']}")
        return

    runtime = boto3.client("sagemaker-runtime")
    response = runtime.invoke_endpoint(
        EndpointName=endpoint,
        ContentType="application/json",
        Accept="application/json",
        Body=json.dumps({"text": args.text, "top_k": args.top_k}),
    )
    print(json.dumps(json.loads(response["Body"].read()), indent=2))


if __name__ == "__main__":
    main()
