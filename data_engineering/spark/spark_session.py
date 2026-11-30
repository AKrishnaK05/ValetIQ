"""
Spark Session Factory configured for Windows/Linux local Parquet & Medallion execution.
"""

from __future__ import annotations

import os
from pathlib import Path
from pyspark.sql import SparkSession


def get_spark(app_name: str = "ValetIQ-DataPlatform") -> SparkSession:
    # Ensure HADOOP_HOME is set on Windows if C:\hadoop exists
    if os.name == "nt" and "HADOOP_HOME" not in os.environ and Path(r"C:\hadoop").exists():
        os.environ["HADOOP_HOME"] = r"C:\hadoop"

    builder = (
        SparkSession.builder.appName(app_name)
        .master("local[*]")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.driver.memory", "3g")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.compression.codec", "snappy")
    )
    return builder.getOrCreate()
