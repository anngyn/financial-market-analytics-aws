"""
monitoring_stack.py
Provisions CloudWatch resources:
log groups for Lambda and Glue, metric filters for pipeline errors,
and alarms that fire on ingestion failure or DQ degradation.
"""

import aws_cdk as cdk
from aws_cdk import (
    aws_cloudwatch as cw,
    aws_cloudwatch_actions as cw_actions,
    aws_logs as logs,
    aws_sns as sns,
)
from constructs import Construct

from stacks.orchestration_stack import OrchestrationStack
from stacks.glue_stack import GlueStack


class MonitoringStack(cdk.Stack):
    """CloudWatch log groups, metric filters, and pipeline alarms."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        orchestration_stack: OrchestrationStack,
        glue_stack: GlueStack,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ── SNS topic for alarm notifications ─────────────────────────
        # Subscribe your email via AWS Console or CDK after deploy.
        self.alarm_topic = sns.Topic(
            self, "AlarmTopic",
            topic_name="financial-market-pipeline-alarms",
            display_name="Financial Market Pipeline Alerts",
        )

        # ── Log groups ─────────────────────────────────────────────────

        # Lambda logs (Lambda auto-creates this, but CDK manages retention)
        self.lambda_log_group = logs.LogGroup(
            self, "LambdaLogGroup",
            log_group_name=f"/aws/lambda/{orchestration_stack.ingest_lambda.function_name}",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # Step Functions execution logs
        self.sfn_log_group = logs.LogGroup(
            self, "SfnLogGroup",
            log_group_name="/aws/states/financial-market-etl-pipeline",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # Glue job logs (Glue writes here automatically)
        self.glue_log_group = logs.LogGroup(
            self, "GlueLogGroup",
            log_group_name="/aws-glue/jobs/financial-market",
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # ── Metric filters ─────────────────────────────────────────────
        # Extract ERROR counts from Lambda logs as a custom metric.

        lambda_error_filter = logs.MetricFilter(
            self, "LambdaErrorFilter",
            log_group=self.lambda_log_group,
            metric_namespace="FinancialMarket/Pipeline",
            metric_name="IngestionErrors",
            filter_pattern=logs.FilterPattern.literal("[level=ERROR]"),
            metric_value="1",
            default_value=0,
        )

        # Extract DQ FAIL count from Glue logs
        dq_fail_filter = logs.MetricFilter(
            self, "DQFailFilter",
            log_group=self.glue_log_group,
            metric_namespace="FinancialMarket/Pipeline",
            metric_name="DataQualityFails",
            filter_pattern=logs.FilterPattern.literal('"status": "FAIL"'),
            metric_value="1",
            default_value=0,
        )

        # ── Alarms ─────────────────────────────────────────────────────

        # Alarm: any ingestion ERROR within a 5-minute window
        ingestion_error_alarm = cw.Alarm(
            self, "IngestionErrorAlarm",
            alarm_name="financial-market-ingestion-error",
            alarm_description="Lambda ingestion logged an ERROR",
            metric=lambda_error_filter.metric(
                period=cdk.Duration.minutes(5),
                statistic="Sum",
            ),
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        )
        ingestion_error_alarm.add_alarm_action(
            cw_actions.SnsAction(self.alarm_topic)
        )

        # Alarm: DQ failures in any 1-hour window
        dq_fail_alarm = cw.Alarm(
            self, "DQFailAlarm",
            alarm_name="financial-market-dq-fail",
            alarm_description="Data quality check FAIL detected in Gold layer",
            metric=dq_fail_filter.metric(
                period=cdk.Duration.hours(1),
                statistic="Sum",
            ),
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        )
        dq_fail_alarm.add_alarm_action(
            cw_actions.SnsAction(self.alarm_topic)
        )

        # Alarm: Step Functions execution failure
        sfn_fail_alarm = cw.Alarm(
            self, "SfnFailAlarm",
            alarm_name="financial-market-pipeline-failed",
            alarm_description="ETL Step Functions execution failed",
            metric=cw.Metric(
                namespace="AWS/States",
                metric_name="ExecutionsFailed",
                dimensions_map={
                    "StateMachineArn": orchestration_stack.state_machine.state_machine_arn,
                },
                period=cdk.Duration.minutes(5),
                statistic="Sum",
            ),
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        )
        sfn_fail_alarm.add_alarm_action(
            cw_actions.SnsAction(self.alarm_topic)
        )

        # ── Dashboard ──────────────────────────────────────────────────
        # Simple CloudWatch dashboard — visible in AWS Console
        self.cw_dashboard = cw.Dashboard(
            self, "PipelineDashboard",
            dashboard_name="FinancialMarketPipeline",
        )
        self.cw_dashboard.add_widgets(
            cw.GraphWidget(
                title="Ingestion Errors (5m)",
                left=[lambda_error_filter.metric(statistic="Sum", period=cdk.Duration.minutes(5))],
                width=8,
            ),
            cw.GraphWidget(
                title="DQ Failures (1h)",
                left=[dq_fail_filter.metric(statistic="Sum", period=cdk.Duration.hours(1))],
                width=8,
            ),
            cw.GraphWidget(
                title="Step Functions Executions Failed",
                left=[cw.Metric(
                    namespace="AWS/States",
                    metric_name="ExecutionsFailed",
                    dimensions_map={
                        "StateMachineArn": orchestration_stack.state_machine.state_machine_arn,
                    },
                    period=cdk.Duration.hours(1),
                    statistic="Sum",
                )],
                width=8,
            ),
        )

        # ── Outputs ────────────────────────────────────────────────────
        cdk.CfnOutput(self, "AlarmTopicArn",
                      value=self.alarm_topic.topic_arn,
                      description="SNS topic for pipeline alarms — subscribe your email here")
        cdk.CfnOutput(self, "CloudWatchDashboard",
                      value=f"https://console.aws.amazon.com/cloudwatch/home#dashboards:name=FinancialMarketPipeline",
                      description="CloudWatch monitoring dashboard URL")
