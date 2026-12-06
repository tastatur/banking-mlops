"""The SageMaker pipeline: preprocess -> train -> evaluate -> gate -> register.

Nothing in this file trains a model. It only *describes* the steps and how data
flows between them. `pipeline.upsert()` sends that description (a JSON document)
to SageMaker, and SageMaker runs the jobs.

Written for the SageMaker Python SDK v3 (pip install "sagemaker>=3,<4").
"""

import os

from sagemaker.core import image_uris
from sagemaker.core.model_metrics import MetricsSource, ModelMetrics
from sagemaker.core.processing import ScriptProcessor
from sagemaker.core.shapes import (
    OutputDataConfig,
    ProcessingInput,
    ProcessingOutput,
    ProcessingS3Input,
    ProcessingS3Output,
)
from sagemaker.core.workflow.conditions import ConditionGreaterThanOrEqualTo
from sagemaker.core.workflow.execution_variables import ExecutionVariables
from sagemaker.core.workflow.functions import Join, JsonGet
from sagemaker.core.workflow.parameters import ParameterFloat, ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.core.workflow.properties import PropertyFile
from sagemaker.mlops.workflow.condition_step import ConditionStep
from sagemaker.mlops.workflow.fail_step import FailStep
from sagemaker.mlops.workflow.model_step import ModelStep
from sagemaker.mlops.workflow.pipeline import Pipeline
from sagemaker.mlops.workflow.steps import ProcessingStep, TrainingStep
from sagemaker.serve.model_builder import ModelBuilder
from sagemaker.train import ModelTrainer
from sagemaker.train.configs import Compute, InputData, SourceCode

SRC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")

# One AWS-managed container image is used for every step: processing, training
# and serving. It ships Python with scikit-learn and pandas preinstalled.
SKLEARN_VERSION = "1.2-1"


def get_pipeline(
    *,
    region: str,
    role_arn: str,
    bucket: str,
    pipeline_name: str,
    model_package_group: str,
    sagemaker_session=None,
) -> Pipeline:
    session = sagemaker_session or PipelineSession(default_bucket=bucket)

    image_uri = image_uris.retrieve(
        framework="sklearn",
        region=region,
        version=SKLEARN_VERSION,
        py_version="py3",
        instance_type="ml.m5.large",
    )

    # ------------------------------------------------------------------
    # Parameters: values you can change per run without touching the code.
    # ------------------------------------------------------------------
    input_data = ParameterString(name="InputDataUri", default_value=f"s3://{bucket}/data/raw/v1")
    instance_type = ParameterString(name="InstanceType", default_value="ml.m5.large")
    # Hyperparameters travel to the training job as strings, so they are
    # declared as string parameters. train.py converts them with argparse.
    reg_strength = ParameterString(name="RegularizationC", default_value="10.0")
    ngram_max = ParameterString(name="NgramMax", default_value="2")
    accuracy_threshold = ParameterFloat(name="AccuracyThreshold", default_value=0.85)
    approval_status = ParameterString(
        name="ModelApprovalStatus", default_value="PendingManualApproval"
    )

    # Every execution writes under its own S3 folder, so runs never overwrite
    # each other and any result can be traced back to the run that made it.
    def run_uri(*parts: str) -> Join:
        return Join(
            on="/",
            values=[
                f"s3://{bucket}/pipeline-runs",
                ExecutionVariables.PIPELINE_EXECUTION_ID,
                *parts,
            ],
        )

    def output(name: str, s3_uri) -> ProcessingOutput:
        return ProcessingOutput(
            output_name=name,
            s3_output=ProcessingS3Output(
                s3_uri=s3_uri,
                local_path=f"/opt/ml/processing/output/{name}",
                s3_upload_mode="EndOfJob",
            ),
        )

    def s3_input(name: str, s3_uri, local_path: str) -> ProcessingInput:
        return ProcessingInput(
            input_name=name,
            s3_input=ProcessingS3Input(
                s3_uri=s3_uri,
                local_path=local_path,
                s3_data_type="S3Prefix",
                s3_input_mode="File",
            ),
        )

    # ------------------------------------------------------------------
    # Step 1: preprocess (Processing job)
    # ------------------------------------------------------------------
    preprocessor = ScriptProcessor(
        image_uri=image_uri,
        command=["python3"],
        role=role_arn,
        instance_type=instance_type,
        instance_count=1,
        base_job_name="banking77-preprocess",
        sagemaker_session=session,
    )
    step_preprocess = ProcessingStep(
        name="Preprocess",
        step_args=preprocessor.run(
            code=os.path.join(SRC_DIR, "preprocess.py"),
            inputs=[s3_input("raw", input_data, "/opt/ml/processing/input")],
            outputs=[
                output("train", run_uri("data", "train")),
                output("validation", run_uri("data", "validation")),
                output("test", run_uri("data", "test")),
                output("report", run_uri("data", "report")),
            ],
        ),
    )
    preprocess_outputs = step_preprocess.properties.ProcessingOutputConfig.Outputs

    # ------------------------------------------------------------------
    # Step 2: train (Training job)
    # ------------------------------------------------------------------
    trainer = ModelTrainer(
        training_image=image_uri,
        source_code=SourceCode(source_dir=SRC_DIR, entry_script="train.py"),
        compute=Compute(instance_type=instance_type, instance_count=1),
        hyperparameters={"c": reg_strength, "ngram_max": ngram_max, "min_df": 1},
        output_data_config=OutputDataConfig(s3_output_path=run_uri("model")),
        input_data_config=[
            InputData(
                channel_name="train",
                data_source=preprocess_outputs["train"].S3Output.S3Uri,
                content_type="text/csv",
            ),
            InputData(
                channel_name="validation",
                data_source=preprocess_outputs["validation"].S3Output.S3Uri,
                content_type="text/csv",
            ),
        ],
        base_job_name="banking77-train",
        role=role_arn,
        sagemaker_session=session,
    )
    step_train = TrainingStep(name="Train", step_args=trainer.train())
    model_artifact = step_train.properties.ModelArtifacts.S3ModelArtifacts

    # ------------------------------------------------------------------
    # Step 3: evaluate on the test set (Processing job)
    # ------------------------------------------------------------------
    evaluator = ScriptProcessor(
        image_uri=image_uri,
        command=["python3"],
        role=role_arn,
        instance_type=instance_type,
        instance_count=1,
        base_job_name="banking77-evaluate",
        sagemaker_session=session,
    )
    # Tells the pipeline that this output contains a JSON file it may read.
    evaluation_report = PropertyFile(
        name="EvaluationReport", output_name="evaluation", path="evaluation.json"
    )
    step_evaluate = ProcessingStep(
        name="Evaluate",
        step_args=evaluator.run(
            code=os.path.join(SRC_DIR, "evaluate.py"),
            inputs=[
                s3_input("model", model_artifact, "/opt/ml/processing/model"),
                s3_input(
                    "test", preprocess_outputs["test"].S3Output.S3Uri, "/opt/ml/processing/test"
                ),
            ],
            outputs=[output("evaluation", run_uri("evaluation"))],
            arguments=["--output-dir", "/opt/ml/processing/output/evaluation"],
        ),
        property_files=[evaluation_report],
    )

    # ------------------------------------------------------------------
    # Step 4b: register the model version (only reached if the gate passes)
    # ------------------------------------------------------------------
    model_builder = ModelBuilder(
        s3_model_data_url=model_artifact,
        image_uri=image_uri,
        env_vars={
            # Load src/inference.py from the code/ folder inside model.tar.gz.
            "SAGEMAKER_PROGRAM": "inference.py",
            "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
            "SAGEMAKER_MODEL_SERVER_WORKERS": "1",
        },
        role_arn=role_arn,
        sagemaker_session=session,
    )
    step_register = ModelStep(
        name="RegisterModel",
        step_args=model_builder.register(
            model_package_group_name=model_package_group,
            content_types=["application/json"],
            response_types=["application/json"],
            inference_instances=["ml.t2.medium", "ml.m5.large"],
            approval_status=approval_status,
            description="Banking77 intent classifier (TF-IDF + logistic regression)",
            model_metrics=ModelMetrics(
                model_statistics=MetricsSource(
                    s3_uri=run_uri("evaluation", "evaluation.json"),
                    content_type="application/json",
                )
            ),
        ),
    )

    # ------------------------------------------------------------------
    # Step 4a: stop the run with a clear message if the gate fails
    # ------------------------------------------------------------------
    step_fail = FailStep(
        name="AccuracyTooLow",
        error_message=Join(
            on=" ", values=["Test accuracy is below the threshold of", accuracy_threshold]
        ),
    )

    # ------------------------------------------------------------------
    # Step 4: the quality gate
    # ------------------------------------------------------------------
    # Read one number out of the evaluation.json that step 3 produced.
    accuracy = JsonGet(
        step_name=step_evaluate.name,
        property_file=evaluation_report,
        json_path="multiclass_classification_metrics.accuracy.value",
    )
    step_gate = ConditionStep(
        name="QualityGate",
        conditions=[ConditionGreaterThanOrEqualTo(left=accuracy, right=accuracy_threshold)],
        if_steps=[step_register],
        else_steps=[step_fail],
    )

    return Pipeline(
        name=pipeline_name,
        parameters=[
            input_data,
            instance_type,
            reg_strength,
            ngram_max,
            accuracy_threshold,
            approval_status,
        ],
        steps=[step_preprocess, step_train, step_evaluate, step_gate],
        sagemaker_session=session,
    )
