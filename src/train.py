"""Pipeline step 2: train the intent classifier.

Runs inside a SageMaker Training job. SageMaker downloads each input channel to
/opt/ml/input/data/<channel>, passes hyperparameters as command-line arguments
(--c 10.0 --ngram_max 2 ...), and uploads whatever is written to /opt/ml/model
as model.tar.gz when the script exits.

The model is one scikit-learn Pipeline (TF-IDF + logistic regression). All text
handling lives inside that Pipeline, so the endpoint applies exactly the same
transformation as training did. That is how you avoid training/serving skew.
"""

import argparse
import json
import os
import shutil

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.pipeline import Pipeline


def build_model(c: float, ngram_max: int, min_df: int) -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",
                    ngram_range=(1, ngram_max),
                    min_df=min_df,
                    sublinear_tf=True,
                ),
            ),
            ("clf", LogisticRegression(C=c, max_iter=1000)),
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    # Hyperparameters. The names match the keys set in pipelines/pipeline.py.
    parser.add_argument("--c", type=float, default=10.0)
    parser.add_argument("--ngram_max", type=int, default=2)
    parser.add_argument("--min_df", type=int, default=1)
    # Locations. Inside SageMaker the SM_* variables are set for you.
    parser.add_argument(
        "--train-dir", default=os.environ.get("SM_CHANNEL_TRAIN", "/opt/ml/input/data/train")
    )
    parser.add_argument(
        "--validation-dir",
        default=os.environ.get("SM_CHANNEL_VALIDATION", "/opt/ml/input/data/validation"),
    )
    parser.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model"))
    args, _unknown = parser.parse_known_args()

    train = pd.read_csv(os.path.join(args.train_dir, "train.csv"))
    validation = pd.read_csv(os.path.join(args.validation_dir, "validation.csv"))

    model = build_model(args.c, args.ngram_max, args.min_df)
    model.fit(train["text"], train["label"])

    val_accuracy = accuracy_score(validation["label"], model.predict(validation["text"]))
    # Printed in this form so it is easy to find in CloudWatch logs.
    print(f"validation_accuracy={val_accuracy:.4f}")

    os.makedirs(args.model_dir, exist_ok=True)
    joblib.dump(model, os.path.join(args.model_dir, "model.joblib"))
    with open(os.path.join(args.model_dir, "training_summary.json"), "w") as f:
        json.dump(
            {
                "validation_accuracy": float(val_accuracy),
                "hyperparameters": {
                    "c": args.c,
                    "ngram_max": args.ngram_max,
                    "min_df": args.min_df,
                },
                "train_rows": int(len(train)),
                "classes": sorted(model.classes_.tolist()),
            },
            f,
            indent=2,
        )

    # Ship the serving code inside the model artifact (model.tar.gz/code/).
    # The endpoint container is told to load it from there, so the model and
    # the code that serves it are always versioned together.
    code_dir = os.path.join(args.model_dir, "code")
    os.makedirs(code_dir, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    shutil.copy(os.path.join(here, "inference.py"), os.path.join(code_dir, "inference.py"))


if __name__ == "__main__":
    main()
