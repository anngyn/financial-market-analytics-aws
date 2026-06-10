"""
glue_stack.py
Provisions AWS Glue resources:
Glue Data Catalog database, S3-backed crawlers for each layer,
and PySpark ETL jobs for Bronze→Silver→Gold transforms.
"""

import aws_cdk as cdk
from aws_cdk import (
    aws_glue as glue,
    aws_s3_assets as s3_assets,
)
from constructs import Construct

from stacks.data_lake_stack import DataLakeStack


class GlueStack(cdk.Stack):
    """Glue Data Catalog, crawlers, and ETL jobs."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_stack: DataLakeStack,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket = data_lake_stack.data_lake_bucket
        glue_role_arn = data_lake_stack.glue_role.role_arn
        bucket_name = bucket.bucket_name

        # ── Glue Database ──────────────────────────────────────────────
        # Central metadata catalog for all layers
        self.database = glue.CfnDatabase(
            self, "GlueDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name="financial_market_db",
                description="Vietnamese stock market analytics — VN30 basket",
            ),
        )

        # ── Crawlers ───────────────────────────────────────────────────
        # Crawlers auto-detect schema and update Glue Catalog.
        # Schedule: daily at 02:00 UTC (before trading hours Asia/Ho_Chi_Minh)

        crawler_schedule = "cron(0 2 * * ? *)"

        def make_crawler(name: str, s3_prefix: str) -> glue.CfnCrawler:
            return glue.CfnCrawler(
                self, name,
                name=name,
                role=glue_role_arn,
                database_name="financial_market_db",
                targets=glue.CfnCrawler.TargetsProperty(
                    s3_targets=[
                        glue.CfnCrawler.S3TargetProperty(
                            path=f"s3://{bucket_name}/{s3_prefix}",
                        )
                    ]
                ),
                schedule=glue.CfnCrawler.ScheduleProperty(
                    schedule_expression=crawler_schedule,
                ),
                # Merge new partitions without rebuilding the entire table
                recrawl_policy=glue.CfnCrawler.RecrawlPolicyProperty(
                    recrawl_behavior="CRAWL_NEW_FOLDERS_ONLY",
                ),
                schema_change_policy=glue.CfnCrawler.SchemaChangePolicyProperty(
                    update_behavior="UPDATE_IN_DATABASE",
                    delete_behavior="LOG",
                ),
            )

        self.crawler_silver_prices   = make_crawler("crawler-silver-stock-prices",   "silver/stock_prices/")
        self.crawler_silver_profiles = make_crawler("crawler-silver-company-profiles","silver/company_profiles/")
        self.crawler_gold_features   = make_crawler("crawler-gold-stock-features",    "gold/stock_daily_features/")
        self.crawler_gold_portfolio  = make_crawler("crawler-gold-portfolio",         "gold/portfolio_performance/")
        self.crawler_gold_summary    = make_crawler("crawler-gold-market-summary",    "gold/market_summary/")

        # All crawlers depend on the database existing
        for crawler in [
            self.crawler_silver_prices, self.crawler_silver_profiles,
            self.crawler_gold_features, self.crawler_gold_portfolio,
            self.crawler_gold_summary,
        ]:
            crawler.add_dependency(self.database)

        # ── Glue ETL Jobs ──────────────────────────────────────────────
        # PySpark jobs mirror the local etl/ scripts.
        # Script paths point to S3 where you upload etl/*.py before deploy.

        etl_script_bucket = f"s3://{bucket_name}/glue-scripts"

        common_job_args = {
            "--enable-metrics": "",
            "--enable-continuous-cloudwatch-log": "true",
            "--enable-spark-ui": "true",
            "--spark-event-logs-path": f"s3://{bucket_name}/spark-logs/",
            "--TempDir": f"s3://{bucket_name}/glue-temp/",
        }

        def make_job(job_id: str, script_name: str, description: str) -> glue.CfnJob:
            return glue.CfnJob(
                self, job_id,
                name=job_id,
                role=glue_role_arn,
                description=description,
                command=glue.CfnJob.JobCommandProperty(
                    name="glueetl",
                    python_version="3",
                    script_location=f"{etl_script_bucket}/{script_name}",
                ),
                default_arguments={
                    **common_job_args,
                    "--S3_BUCKET": bucket_name,
                },
                glue_version="4.0",
                # 2 DPUs = smallest viable for daily VN30 10-ticker workload
                number_of_workers=2,
                worker_type="G.1X",
                timeout=60,  # minutes
                execution_property=glue.CfnJob.ExecutionPropertyProperty(
                    max_concurrent_runs=1,
                ),
            )

        self.job_transform_prices = make_job(
            "job-transform-stock-prices",
            "transform_stock_prices.py",
            "Bronze → Silver: clean and validate stock price data",
        )
        self.job_transform_profiles = make_job(
            "job-transform-company-profiles",
            "transform_company_profiles.py",
            "Bronze → Silver: clean company profile data",
        )
        self.job_transform_holdings = make_job(
            "job-transform-portfolio-holdings",
            "transform_portfolio_holdings.py",
            "Bronze → Silver: clean portfolio holdings data",
        )
        self.job_financial_metrics = make_job(
            "job-financial-metrics",
            "financial_metrics.py",
            "Silver → Gold: compute stock features and portfolio metrics",
        )
        self.job_data_quality = make_job(
            "job-data-quality",
            "data_quality.py",
            "Gold: run DQ checks and write data_quality_report.csv",
        )

        # ── Outputs ────────────────────────────────────────────────────
        cdk.CfnOutput(self, "GlueDatabaseName",
                      value="financial_market_db",
                      description="Glue Data Catalog database name")
        cdk.CfnOutput(self, "GlueScriptBucket",
                      value=etl_script_bucket,
                      description="Upload etl/*.py scripts here before running jobs")
