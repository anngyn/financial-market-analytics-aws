"""
data_lake_stack.py
Provisions the core data lake infrastructure:
S3 buckets for Bronze/Silver/Gold/Athena output, and IAM roles
for Lambda ingestion and Glue ETL jobs.
"""

import aws_cdk as cdk
from aws_cdk import (
    aws_iam as iam,
    aws_s3 as s3,
    RemovalPolicy,
)
from constructs import Construct


class DataLakeStack(cdk.Stack):
    """S3 data lake buckets and IAM roles."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket_name = self.node.try_get_context("bucketName") or "financial-market-data-lake"

        # ── S3: main data lake bucket ──────────────────────────────────
        # Single bucket with prefix-based layer separation (Bronze/Silver/Gold).
        # Versioning enabled for data lineage.
        self.data_lake_bucket = s3.Bucket(
            self, "DataLakeBucket",
            bucket_name=bucket_name,
            versioned=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            removal_policy=RemovalPolicy.RETAIN,  # never auto-delete on cdk destroy
            lifecycle_rules=[
                # Bronze raw data: transition to IA after 30 days, Glacier after 90
                s3.LifecycleRule(
                    id="BronzeLifecycle",
                    prefix="bronze/",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.INFREQUENT_ACCESS,
                            transition_after=cdk.Duration.days(30),
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER,
                            transition_after=cdk.Duration.days(90),
                        ),
                    ],
                ),
            ],
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
        )

        # ── S3: Athena query results bucket ────────────────────────────
        # Separate bucket keeps query costs and lifecycle independent.
        self.athena_output_bucket = s3.Bucket(
            self, "AthenaOutputBucket",
            bucket_name=f"{bucket_name}-athena-output",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            lifecycle_rules=[
                # Athena results expire after 7 days — they're disposable
                s3.LifecycleRule(
                    id="AthenaResultsExpiry",
                    expiration=cdk.Duration.days(7),
                ),
            ],
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
        )

        # ── IAM: Lambda execution role ─────────────────────────────────
        # Least-privilege: S3 read/write to data lake + CloudWatch logs
        self.lambda_role = iam.Role(
            self, "LambdaIngestionRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            role_name="financial-market-lambda-role",
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSLambdaBasicExecutionRole"
                ),
            ],
        )
        self.data_lake_bucket.grant_read_write(self.lambda_role)

        # ── IAM: Glue job role ─────────────────────────────────────────
        # Glue needs S3 full access to data lake + Glue service permissions
        self.glue_role = iam.Role(
            self, "GlueETLRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
            role_name="financial-market-glue-role",
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSGlueServiceRole"),
            ],
        )
        self.data_lake_bucket.grant_read_write(self.glue_role)

        # ── IAM: Step Functions execution role ─────────────────────────
        # Needs to invoke Lambda and start Glue jobs
        self.sfn_role = iam.Role(
            self, "StepFunctionsRole",
            assumed_by=iam.ServicePrincipal("states.amazonaws.com"),
            role_name="financial-market-sfn-role",
        )
        self.sfn_role.add_to_policy(iam.PolicyStatement(
            actions=["lambda:InvokeFunction"],
            resources=["*"],
        ))
        self.sfn_role.add_to_policy(iam.PolicyStatement(
            actions=["glue:StartJobRun", "glue:GetJobRun", "glue:GetJobRuns"],
            resources=["*"],
        ))

        # ── Outputs ────────────────────────────────────────────────────
        cdk.CfnOutput(self, "DataLakeBucketName",
                      value=self.data_lake_bucket.bucket_name,
                      description="Main S3 data lake bucket")
        cdk.CfnOutput(self, "AthenaOutputBucketName",
                      value=self.athena_output_bucket.bucket_name,
                      description="Athena query results bucket")
        cdk.CfnOutput(self, "LambdaRoleArn",
                      value=self.lambda_role.role_arn,
                      description="Lambda ingestion IAM role ARN")
        cdk.CfnOutput(self, "GlueRoleArn",
                      value=self.glue_role.role_arn,
                      description="Glue ETL IAM role ARN")
