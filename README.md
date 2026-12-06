# banking77-mlops

A small but complete MLOps project on AWS. A SageMaker pipeline trains an intent
classifier on the [Banking77](https://huggingface.co/datasets/PolyAI/banking77)
dataset, a quality gate decides whether the model may be registered, a human
approves it, and the approval deploys it to an endpoint.

    git push ──> GitHub Actions ──> SageMaker pipeline
                                      preprocess -> train -> evaluate -> gate -> register
    approve in model registry ──> EventBridge ──> Lambda ──> SageMaker endpoint

## Layout

| Path | What it is |
| --- | --- |
| `src/` | Code that runs inside SageMaker jobs: `preprocess.py`, `train.py`, `evaluate.py`, and `inference.py` for the endpoint |
| `pipelines/pipeline.py` | The pipeline definition (SageMaker Python SDK v3) |
| `pipelines/run.py` | Command line: `upsert`, `start`, `status` |
| `scripts/` | Helpers: load data to S3, run everything locally, approve a model, call the endpoint, clean up |
| `infra/` | Terraform: S3 bucket, IAM roles, model registry group, GitHub OIDC, deployment Lambda and EventBridge rule |
| `tests/` | Unit tests that need no AWS account |
| `.github/workflows/` | `ci.yml` (checks) and `train.yml` (runs the pipeline on push to main) |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

pytest -q                          # unit tests, no AWS needed
python -m scripts.run_local        # train and evaluate on your laptop

cd infra
cp terraform.tfvars.example terraform.tfvars   # set github_repository
terraform init && terraform apply
cd ..

export AWS_REGION=eu-central-1
python -m scripts.ingest_data --version v1     # Banking77 -> S3
python -m pipelines.run upsert                 # create the pipeline
python -m pipelines.run start --wait           # run it, about 15 minutes
python -m scripts.model_registry list
python -m scripts.model_registry approve       # triggers the deployment
python -m scripts.invoke_endpoint --status     # wait for InService
python -m scripts.invoke_endpoint "I lost my card"
```

## Clean up

```bash
python -m scripts.cleanup --yes
cd infra && terraform destroy
```

The lab document that accompanies this repository explains every step.
