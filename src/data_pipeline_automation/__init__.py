"""Data Pipeline Automation Toolkit.

Production-grade utilities for data cleaning, format conversion, schema validation,
and database loading pipelines.
"""

__version__ = "1.0.0"
__author__ = "Abdelrahman Abouzed"

from data_pipeline_automation.tools import (
    execute_csv_excel_deduper_transformer,
    execute_json_schema_validator_repair,
    execute_phone_email_normalizer,
    execute_sqlite_batch_loader,
    execute_dataset_diff_engine,
    execute_xml_yaml_json_converter,
    execute_data_anonymizer_pseudonymizer,
    execute_columnar_stats_profiler,
    execute_log_regex_slicer,
    execute_text_encoding_normalizer,
)

__all__ = [
    "__version__",
    "__author__",
    "execute_csv_excel_deduper_transformer",
    "execute_json_schema_validator_repair",
    "execute_phone_email_normalizer",
    "execute_sqlite_batch_loader",
    "execute_dataset_diff_engine",
    "execute_xml_yaml_json_converter",
    "execute_data_anonymizer_pseudonymizer",
    "execute_columnar_stats_profiler",
    "execute_log_regex_slicer",
    "execute_text_encoding_normalizer",
]
