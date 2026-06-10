"""
orchestration_stack.py
Provisions the orchestration layer:
Lambda ingestion function, EventBridge daily schedule,
and Step Functions state machine that runs the full ETL pipeline.
"""

import json

import aws_cdk as cdk
from aws_cdk import (
    aws_events as events,
    aws_events_targets as targets,
    aws_lambda as lambda_,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as sfn_tasks,
)
from constructs import Construct

from stacks.data_lake_stack import DataLakeStack


class OrchestrationStack(cdk.Stack):
    """Lambda + EventBridge schedule + Step Functions pipeline."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_stack: DataLakeStack,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket_name = data_lake_stack.data_lake_bucket.bucket_name
        lambda_role = data_lake_stack.lambda_role

        # ── Lambda: ingestion function ─────────────────────────────────
        # Packages ingestion/ directory as Lambda deployment.
        # In production, build a zip via CI/CD or use Docker image Lambda.
        self.ingest_lambda = lambda_.Function(
            self, "IngestionLambda",
            function_name="financial-market-ingest",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="lambda_handler.handler",
            # Code path: ingestion/ directory zipped by CDK asset bundler
            code=lambda_.Code.from_asset(
                "../../ingestion",
                # Bundling installs dependencies inside the asset
                bundling=cdk.BundlingOptions(
                    image=lambda_.Runtime.PYTHON_3_11.bundling_image,
                    command=[
                        "bash", "-c",
                        "pip install vnstock pandas numpy --target /asset-output && cp -r . /asset-output",
                    ],
                ),
            ),
            role=lambda_role,
            timeout=cdk.Duration.minutes(15),
            memory_size=1024,
            environment={
                "LOCAL_MODE": "false",
                "S3_BUCKET_NAME": bucket_name,
                "VNSTOCK_SOURCE": "VCI",
                "USE_MOCK_FALLBACK": "true",
                "HISTORY_START_DATE": "2023-01-01",
                "HISTORY_END_DATE": "2025-01-01",
                "TICKERS": "FPT,VNM,VIC,HPG,VHM,TCB,BID,VCB,MWG,SSI",
                "LOG_LEVEL": "INFO",
            },
            description="Daily ingestion: vnstock3 → S3 Bronze layer",
        )

        # ── Step Functions: ETL state machine ──────────────────────────
        # Chains: Ingest → Transform (parallel) → Metrics → DQ check
        # Glue job tasks use .sync integration (wait for completion).

        sfn_role = data_lake_stack.sfn_role

        def glue_task(task_id: str, job_name: str) -> sfn_tasks.GlueStartJobRun:
            """Helper: Glue job task with .sync and error catching."""
            return sfn_tasks.GlueStartJobRun(
                None, task_id,  # scope set by state machine
                glue_job_name=job_name,
                integration_pattern=sfn.IntegrationPattern.RUN_JOB,
                arguments=sfn.TaskInput.from_object({
                    "--S3_BUCKET": bucket_name,
                }),
                result_path=f"$.{task_id.replace('-', '_')}Result",
            )

        # Step 1: Lambda ingestion
        step_ingest = sfn_tasks.LambdaInvoke(
            self, "StepIngest",
            lambda_function=self.ingest_lambda,
            payload=sfn.TaskInput.from_object({
                "tickers": "FPT,VNM,VIC,HPG,VHM,TCB,BID,VCB,MWG,SSI",
                "action": "ingest_daily",
            }),
            result_path="$.ingestResult",
            retry_on_service_exceptions=True,
        )

        # Step 2: Transform prices, profiles, holdings in parallel
        step_transform_prices = sfn_tasks.GlueStartJobRun(
            self, "StepTransformPrices",
            glue_job_name="job-transform-stock-prices",
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            result_path="$.transformPricesResult",
        )
        step_transform_profiles = sfn_tasks.GlueStartJobRun(
            self, "StepTransformProfiles",
            glue_job_name="job-transform-company-profiles",
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            result_path="$.transformProfilesResult",
        )
        step_transform_holdings = sfn_tasks.GlueStartJobRun(
            self, "StepTransformHoldings",
            glue_job_name="job-transform-portfolio-holdings",
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            result_path="$.transformHoldingsResult",
        )

        # Run all three transforms in parallel — independent of each other
        step_parallel_transforms = sfn.Parallel(
            self, "StepParallelTransforms",
            result_path="$.transformResults",
            comment="Run all Bronze→Silver transforms concurrently",
        )
        step_parallel_transforms.branch(step_transform_prices)
        step_parallel_transforms.branch(step_transform_profiles)
        step_parallel_transforms.branch(step_transform_holdings)

        # Step 3: Compute financial metrics (depends on all Silver data)
        step_metrics = sfn_tasks.GlueStartJobRun(
            self, "StepFinancialMetrics",
            glue_job_name="job-financial-metrics",
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            result_path="$.metricsResult",
        )

        # Step 4: Data quality check
        step_dq = sfn_tasks.GlueStartJobRun(
            self, "StepDataQuality",
            glue_job_name="job-data-quality",
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            result_path="$.dqResult",
        )

        # Chain: Ingest → Parallel Transforms → Metrics → DQ
        definition = (
            step_ingest
            .next(step_parallel_transforms)
            .next(step_metrics)
            .next(step_dq)
        )

        self.state_machine = sfn.StateMachine(
            self, "ETLStateMachine",
            state_machine_name="financial-market-etl-pipeline",
            definition_body=sfn.DefinitionBody.from_chainable(definition),
            role=sfn_role,
            timeout=cdk.Duration.hours(2),
            comment="Daily VN30 ETL pipeline: ingest → transform → metrics → DQ",
        )

        # ── EventBridge: daily trigger ─────────────────────────────────
        # Fires at 01:00 UTC = 08:00 ICT — after HOSE closes at 15:00 ICT
        self.schedule_rule = events.Rule(
            self, "DailySchedule",
            rule_name="financial-market-daily-trigger",
            description="Trigger ETL pipeline daily after HOSE market close",
            schedule=events.Schedule.cron(
                hour="1", minute="0",   # 01:00 UTC = 08:00 ICT next morning
                week_day="MON-FRI",     # trading days only
            ),
        )
        self.schedule_rule.add_target(
            targets.SfnStateMachine(
                self.state_machine,
                input=events.RuleTargetInput.from_object({
                    "source": "EventBridge",
                    "trigger": "daily_schedule",
                }),
            )
        )

        # ── Outputs ────────────────────────────────────────────────────
        cdk.CfnOutput(self, "LambdaFunctionName",
                      value=self.ingest_lambda.function_name,
                      description="Ingestion Lambda function name")
        cdk.CfnOutput(self, "StateMachineArn",
                      value=self.state_machine.state_machine_arn,
                      description="Step Functions ETL state machine ARN")
        cdk.CfnOutput(self, "ScheduleRuleName",
                      value=self.schedule_rule.rule_name,
                      description="EventBridge daily schedule rule")
