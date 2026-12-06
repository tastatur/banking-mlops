"""Run the three job scripts end to end on tiny data, the way SageMaker would."""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src"


def run(script, *args):
    subprocess.run([sys.executable, str(SRC / script), *map(str, args)], check=True)


def test_preprocess_train_evaluate_predict(raw_dir, tmp_path):
    processed, model, evaluation = tmp_path / "processed", tmp_path / "model", tmp_path / "eval"

    run("preprocess.py", "--input-dir", raw_dir, "--output-dir", processed, "--min-classes", 3)
    train = pd.read_csv(processed / "train" / "train.csv")
    test = pd.read_csv(processed / "test" / "test.csv")
    assert not set(train["text"]) & set(test["text"]), "test messages leaked into train"
    report = json.loads((processed / "report" / "preprocess_report.json").read_text())
    assert report["classes"] == 3

    run(
        "train.py",
        "--train-dir", processed / "train",
        "--validation-dir", processed / "validation",
        "--model-dir", model,
        "--c", "10.0",
        "--ngram_max", "2",
    )  # fmt: skip
    assert (model / "model.joblib").exists()
    assert (model / "code" / "inference.py").exists(), "serving code must ship with the model"

    run(
        "evaluate.py",
        "--model-dir",
        model,
        "--test-dir",
        processed / "test",
        "--output-dir",
        evaluation,
    )
    metrics = json.loads((evaluation / "evaluation.json").read_text())
    accuracy = metrics["multiclass_classification_metrics"]["accuracy"]["value"]
    assert accuracy > 0.9

    # Serve a request with the code that was packaged into the model artifact.
    sys.path.insert(0, str(model / "code"))
    import inference

    loaded = inference.model_fn(str(model))
    data = inference.input_fn(
        json.dumps({"text": "I lost my card", "top_k": 2}), "application/json"
    )
    body, content_type = inference.output_fn(inference.predict_fn(data, loaded), "application/json")
    prediction = json.loads(body)["predictions"][0]
    assert content_type == "application/json"
    assert prediction["label"] == "lost_card"
    assert len(prediction["top_k"]) == 2


def test_preprocess_rejects_missing_classes(raw_dir, tmp_path):
    result = subprocess.run(
        [sys.executable, str(SRC / "preprocess.py"), "--input-dir", str(raw_dir),
         "--output-dir", str(tmp_path / "out"), "--min-classes", "77"],
        capture_output=True, text=True,
    )  # fmt: skip
    assert result.returncode != 0
    assert "Expected at least 77 classes" in result.stderr
