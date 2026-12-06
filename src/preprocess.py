"""Pipeline step 1: clean the raw Banking77 CSVs and split them.

Runs inside a SageMaker Processing job. SageMaker copies the S3 input prefix to
/opt/ml/processing/input before the script starts, and uploads everything under
/opt/ml/processing/output/<name> to S3 when it ends. The script itself only
reads and writes local files, which is why it also runs on your laptop.

The container runs an older Python and pandas than your laptop, so this file
sticks to plain, long-supported APIs.
"""

import argparse
import json
import os

import pandas as pd
from sklearn.model_selection import train_test_split

EXPECTED_COLUMNS = ["text", "label"]


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise whitespace and drop rows the model cannot learn from."""
    df = df[EXPECTED_COLUMNS].copy()
    df["text"] = df["text"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    df["label"] = df["label"].astype(str).str.strip()
    df = df[(df["text"] != "") & (df["label"] != "")]
    return df.drop_duplicates(subset="text").reset_index(drop=True)


def validate(train: pd.DataFrame, test: pd.DataFrame, min_classes: int) -> None:
    """Fail the job early when the data is not what the model expects."""
    n_classes = train["label"].nunique()
    if n_classes < min_classes:
        raise ValueError(f"Expected at least {min_classes} classes, found {n_classes}")
    unseen = set(test["label"]) - set(train["label"])
    if unseen:
        raise ValueError(f"Test set has labels missing from train: {sorted(unseen)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", default="/opt/ml/processing/input")
    parser.add_argument("--output-dir", default="/opt/ml/processing/output")
    parser.add_argument("--validation-size", type=float, default=0.1)
    parser.add_argument("--min-classes", type=int, default=77)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    raw_train = pd.read_csv(os.path.join(args.input_dir, "train.csv"))
    raw_test = pd.read_csv(os.path.join(args.input_dir, "test.csv"))

    train_all = clean(raw_train)
    test = clean(raw_test)

    # Leakage guard: a message that is in the test set must not be trained on.
    leaked = train_all["text"].isin(set(test["text"]))
    train_all = train_all[~leaked].reset_index(drop=True)

    validate(train_all, test, args.min_classes)

    train, validation = train_test_split(
        train_all,
        test_size=args.validation_size,
        stratify=train_all["label"],
        random_state=args.seed,
    )

    for name, frame in [("train", train), ("validation", validation), ("test", test)]:
        out_dir = os.path.join(args.output_dir, name)
        os.makedirs(out_dir, exist_ok=True)
        frame.to_csv(os.path.join(out_dir, f"{name}.csv"), index=False)

    report = {
        "raw_rows": {"train": int(len(raw_train)), "test": int(len(raw_test))},
        "clean_rows": {
            "train": int(len(train)),
            "validation": int(len(validation)),
            "test": int(len(test)),
        },
        "removed_as_leakage": int(leaked.sum()),
        "classes": int(train_all["label"].nunique()),
    }
    report_dir = os.path.join(args.output_dir, "report")
    os.makedirs(report_dir, exist_ok=True)
    with open(os.path.join(report_dir, "preprocess_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
