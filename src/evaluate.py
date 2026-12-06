"""Pipeline step 3: score the trained model on the held-out test set.

Runs inside a SageMaker Processing job. Inputs are the model.tar.gz written by
the training step and the test split written by the preprocessing step. The
output, evaluation.json, is what the quality gate reads and what the model
registry stores next to the model version.
"""

import argparse
import json
import os
import tarfile

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score


def load_model(model_dir: str):
    """Load model.joblib, unpacking model.tar.gz first when it is present."""
    archive = os.path.join(model_dir, "model.tar.gz")
    if os.path.exists(archive):
        with tarfile.open(archive) as tar:
            tar.extractall(model_dir)
    return joblib.load(os.path.join(model_dir, "model.joblib"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default="/opt/ml/processing/model")
    parser.add_argument("--test-dir", default="/opt/ml/processing/test")
    parser.add_argument("--output-dir", default="/opt/ml/processing/evaluation")
    args = parser.parse_args()

    model = load_model(args.model_dir)
    test = pd.read_csv(os.path.join(args.test_dir, "test.csv"))
    predicted = model.predict(test["text"])

    accuracy = float(accuracy_score(test["label"], predicted))
    macro_f1 = float(f1_score(test["label"], predicted, average="macro"))
    weighted_f1 = float(f1_score(test["label"], predicted, average="weighted"))

    # Layout that the SageMaker model registry understands for model quality
    # metrics. The gate reads multiclass_classification_metrics.accuracy.value.
    evaluation = {
        "multiclass_classification_metrics": {
            "accuracy": {"value": accuracy, "standard_deviation": "NaN"},
            "macro_f1": {"value": macro_f1, "standard_deviation": "NaN"},
            "weighted_f1": {"value": weighted_f1, "standard_deviation": "NaN"},
        },
        "test_rows": int(len(test)),
    }

    os.makedirs(args.output_dir, exist_ok=True)
    with open(os.path.join(args.output_dir, "evaluation.json"), "w") as f:
        json.dump(evaluation, f, indent=2)

    # Per-intent precision and recall: the first place to look when the gate fails.
    per_class = classification_report(test["label"], predicted, output_dict=True, zero_division=0)
    with open(os.path.join(args.output_dir, "classification_report.json"), "w") as f:
        json.dump(per_class, f, indent=2)

    print(json.dumps(evaluation))


if __name__ == "__main__":
    main()
