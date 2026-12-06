import os

import pandas as pd
import pytest

# Fake credentials, so a test can never touch a real AWS account.
os.environ.update(
    AWS_ACCESS_KEY_ID="testing",
    AWS_SECRET_ACCESS_KEY="testing",
    AWS_SESSION_TOKEN="testing",
    AWS_DEFAULT_REGION="eu-central-1",
    AWS_REGION="eu-central-1",
    SAGEMAKER_VALIDATE_ROLE="false",
)

INTENTS = {
    "card_arrival": [
        "when will my card arrive",
        "my card has not arrived",
        "still waiting for card",
    ],
    "lost_card": ["i lost my card", "my card was stolen", "cannot find my card anywhere"],
    "exchange_rate": ["what is the exchange rate", "which rate do you use", "rate for euros"],
}


@pytest.fixture
def raw_dir(tmp_path):
    """A tiny stand-in for the Banking77 CSVs: 3 intents, 30 messages each."""
    rows = [
        {"text": f"{text} {i}", "label": label}
        for label, texts in INTENTS.items()
        for text in texts
        for i in range(10)
    ]
    frame = pd.DataFrame(rows)
    directory = tmp_path / "raw"
    directory.mkdir()
    frame.to_csv(directory / "train.csv", index=False)
    # The test split deliberately repeats two training rows, to exercise the leakage guard.
    test = pd.concat([frame.sample(15, random_state=0), frame.head(2)])
    test.to_csv(directory / "test.csv", index=False)
    return directory
