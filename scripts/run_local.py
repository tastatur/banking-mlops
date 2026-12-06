"""Run preprocess -> train -> evaluate on your laptop, without AWS.

    python -m scripts.run_local

This calls the same three scripts the SageMaker pipeline runs, pointing them at
local folders that mimic the /opt/ml/... layout of the SageMaker containers.
If a step fails here, it would also fail in the cloud, only slower and for money.
"""

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(script: str, *args: str) -> None:
    command = [sys.executable, os.path.join(ROOT, "src", script), *args]
    print("\n$ " + " ".join(command))
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workdir", default=os.path.join(ROOT, ".local_run"))
    parser.add_argument("--c", default="10.0")
    parser.add_argument("--ngram-max", default="2")
    args = parser.parse_args()

    raw = os.path.join(args.workdir, "raw")
    processed = os.path.join(args.workdir, "processed")
    model = os.path.join(args.workdir, "model")
    evaluation = os.path.join(args.workdir, "evaluation")

    if not os.path.exists(os.path.join(raw, "train.csv")):
        from scripts.ingest_data import download

        download(raw)

    run("preprocess.py", "--input-dir", raw, "--output-dir", processed)
    run(
        "train.py",
        "--train-dir", os.path.join(processed, "train"),
        "--validation-dir", os.path.join(processed, "validation"),
        "--model-dir", model,
        "--c", args.c,
        "--ngram_max", args.ngram_max,
    )  # fmt: skip
    run(
        "evaluate.py",
        "--model-dir", model,
        "--test-dir", os.path.join(processed, "test"),
        "--output-dir", evaluation,
    )  # fmt: skip

    # Finally, call the serving code the way the endpoint container would.
    sys.path.insert(0, os.path.join(model, "code"))
    import inference

    loaded = inference.model_fn(model)
    request = json.dumps({"text": "I am still waiting on my card", "top_k": 3})
    result = inference.predict_fn(inference.input_fn(request, "application/json"), loaded)
    print("\nlocal prediction:", json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
