"""Download Banking77 from Hugging Face and store it as versioned raw data.

    python -m scripts.ingest_data --local-dir data/raw          # laptop only
    python -m scripts.ingest_data --version v1                  # upload to S3

The dataset stores labels as numbers 0..76. We write the intent names instead
("card_arrival"), so every later step, and the endpoint response, is readable.
"""

import argparse
import os
import tempfile

DATASET = "PolyAI/banking77"


def download(local_dir: str) -> None:
    from datasets import load_dataset

    dataset = load_dataset(DATASET)
    names = dataset["train"].features["label"].names
    os.makedirs(local_dir, exist_ok=True)
    for split in ("train", "test"):
        frame = dataset[split].to_pandas()
        frame["label"] = frame["label"].map(lambda i: names[i])
        path = os.path.join(local_dir, f"{split}.csv")
        frame[["text", "label"]].to_csv(path, index=False)
        print(f"wrote {path}: {len(frame)} rows, {frame['label'].nunique()} intents")


def upload(local_dir: str, bucket: str, version: str) -> str:
    import boto3

    s3 = boto3.client("s3")
    prefix = f"data/raw/{version}"
    for split in ("train", "test"):
        key = f"{prefix}/{split}.csv"
        s3.upload_file(os.path.join(local_dir, f"{split}.csv"), bucket, key)
        print(f"uploaded s3://{bucket}/{key}")
    return f"s3://{bucket}/{prefix}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", default="v1", help="folder name under data/raw/ in S3")
    parser.add_argument("--bucket", help="defaults to the bucket Terraform created")
    parser.add_argument("--local-dir", help="only write the CSVs here, do not upload")
    args = parser.parse_args()

    if args.local_dir:
        download(args.local_dir)
        return

    bucket = args.bucket
    if not bucket:
        from pipelines.config import load_config

        bucket = load_config()["bucket"]
    with tempfile.TemporaryDirectory() as tmp:
        download(tmp)
        uri = upload(tmp, bucket, args.version)
    print(f"raw data version '{args.version}' is at {uri}")


if __name__ == "__main__":
    main()
