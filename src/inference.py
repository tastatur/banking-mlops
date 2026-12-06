"""Serving code for the SageMaker scikit-learn container.

The container calls these four functions for you:

    model_fn    once, when the endpoint starts: load the model
    input_fn    per request: turn the HTTP body into Python data
    predict_fn  per request: run the model
    output_fn   per request: turn the result into the HTTP response

Request body (application/json):
    {"text": "I lost my card"}                     one message
    {"texts": ["I lost my card", "..."]}           several messages
    add "top_k": 3 to get the three most likely intents

train.py copies this file into the model artifact, so it is versioned with the
model it serves.
"""

import json
import os

import joblib

JSON = "application/json"


def model_fn(model_dir):
    return joblib.load(os.path.join(model_dir, "model.joblib"))


def input_fn(request_body, request_content_type):
    if request_content_type and not request_content_type.startswith(JSON):
        raise ValueError(f"Unsupported content type: {request_content_type}. Use {JSON}.")
    if isinstance(request_body, (bytes, bytearray)):
        request_body = request_body.decode("utf-8")
    payload = json.loads(request_body)

    if "texts" in payload:
        texts = payload["texts"]
    elif "text" in payload:
        texts = [payload["text"]]
    else:
        raise ValueError('Request must contain "text" or "texts".')
    if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
        raise ValueError('"text" must be a string and "texts" a list of strings.')

    return {"texts": texts, "top_k": max(1, int(payload.get("top_k", 1)))}


def predict_fn(data, model):
    probabilities = model.predict_proba(data["texts"])
    classes = model.classes_
    predictions = []
    for row in probabilities:
        best = row.argsort()[::-1][: data["top_k"]]
        ranked = [{"label": str(classes[i]), "score": round(float(row[i]), 4)} for i in best]
        predictions.append(
            {"label": ranked[0]["label"], "score": ranked[0]["score"], "top_k": ranked}
        )
    return {"predictions": predictions}


def output_fn(prediction, accept):
    body = json.dumps(prediction)
    try:
        # Available inside the SageMaker container only.
        from sagemaker_containers.beta.framework import worker

        return worker.Response(body, mimetype=JSON)
    except ImportError:
        # Local runs and unit tests.
        return body, JSON
