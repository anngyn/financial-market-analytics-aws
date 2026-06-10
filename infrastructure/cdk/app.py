"""
app.py
CDK application entry point.
Instantiates all stacks for the Financial Market Analytics Platform.
Run `cdk synth` to preview — DO NOT deploy without explicit approval.
"""

import aws_cdk as cdk

from stacks.data_lake_stack import DataLakeStack
from stacks.glue_stack import GlueStack
from stacks.orchestration_stack import OrchestrationStack
from stacks.monitoring_stack import MonitoringStack

app = cdk.App()

env = cdk.Environment(
    account=app.node.try_get_context("account"),
    region=app.node.try_get_context("region") or "ap-southeast-1",
)

# ── Stack 1: S3 buckets + IAM roles ───────────────────────────────────
data_lake = DataLakeStack(
    app, "FinancialMarketDataLake",
    env=env,
    description="S3 data lake (Bronze/Silver/Gold) + IAM roles for VN30 analytics",
)

# ── Stack 2: Glue database + crawlers + ETL jobs ──────────────────────
glue = GlueStack(
    app, "FinancialMarketGlue",
    data_lake_stack=data_lake,
    env=env,
    description="Glue Data Catalog, crawlers, and PySpark ETL jobs",
)
glue.add_dependency(data_lake)

# ── Stack 3: Lambda + EventBridge + Step Functions ─────────────────────
orchestration = OrchestrationStack(
    app, "FinancialMarketOrchestration",
    data_lake_stack=data_lake,
    env=env,
    description="Lambda ingestion, EventBridge daily schedule, Step Functions workflow",
)
orchestration.add_dependency(data_lake)

# ── Stack 4: CloudWatch logs + alarms ─────────────────────────────────
monitoring = MonitoringStack(
    app, "FinancialMarketMonitoring",
    orchestration_stack=orchestration,
    glue_stack=glue,
    env=env,
    description="CloudWatch log groups, metric filters, and pipeline alarms",
)
monitoring.add_dependency(orchestration)
monitoring.add_dependency(glue)

app.synth()
