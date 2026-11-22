import sys
from pathlib import Path
_s = str(Path(__file__).resolve().parent.parent)
if _s not in sys.path:
    sys.path.insert(0, _s)

"""Unified Command Line Interface dispatcher for Data Pipeline Automation tools."""

import argparse
import sys
from typing import List, Optional

from data_pipeline_automation.tools.csv_excel_deduper_transformer import build_parser as parse_dedupe, main as main_dedupe
from data_pipeline_automation.tools.json_schema_validator_repair import build_parser as parse_json, main as main_json
from data_pipeline_automation.tools.phone_email_normalizer import build_parser as parse_norm, main as main_norm
from data_pipeline_automation.tools.sqlite_batch_loader import build_parser as parse_sql, main as main_sql
from data_pipeline_automation.tools.dataset_diff_engine import build_parser as parse_diff, main as main_diff
from data_pipeline_automation.tools.xml_yaml_json_converter import build_parser as parse_conv, main as main_conv
from data_pipeline_automation.tools.data_anonymizer_pseudonymizer import build_parser as parse_anon, main as main_anon
from data_pipeline_automation.tools.columnar_stats_profiler import build_parser as parse_prof, main as main_prof
from data_pipeline_automation.tools.log_regex_slicer import build_parser as parse_log, main as main_log
from data_pipeline_automation.tools.text_encoding_normalizer import build_parser as parse_enc, main as main_enc


def build_parser() -> argparse.ArgumentParser:
    """Build unified multi-command argument parser."""
    parser = argparse.ArgumentParser(
        prog="datapipeline-cli",
        description="Data Pipeline Automation: Unified engineering CLI suite.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available pipeline subcommands")

    subparsers.add_parser("dedupe", parents=[parse_dedupe()], add_help=False, help="Deduplicate and clean tabular records")
    subparsers.add_parser("json-repair", parents=[parse_json()], add_help=False, help="Validate and repair JSON syntax/schemas")
    subparsers.add_parser("normalize-contact", parents=[parse_norm()], add_help=False, help="Normalize phone and email fields")
    subparsers.add_parser("sqlite-loader", parents=[parse_sql()], add_help=False, help="Batch ingest datasets into SQLite")
    subparsers.add_parser("dataset-diff", parents=[parse_diff()], add_help=False, help="Differential comparison between datasets")
    subparsers.add_parser("convert", parents=[parse_conv()], add_help=False, help="Interchange between XML, YAML, and JSON")
    subparsers.add_parser("anonymize", parents=[parse_anon()], add_help=False, help="Pseudonymize and mask PII fields")
    subparsers.add_parser("profile", parents=[parse_prof()], add_help=False, help="Profile columnar statistics and distributions")
    subparsers.add_parser("log-slice", parents=[parse_log()], add_help=False, help="Slice and parse unstructured log files")
    subparsers.add_parser("normalize-encoding", parents=[parse_enc()], add_help=False, help="Normalize file encodings to clean UTF-8")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Unified CLI dispatch routine."""
    if argv is None:
        argv = sys.argv[1:]

    parser = build_parser()
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0

    command_map = {
        "dedupe": main_dedupe,
        "json-repair": main_json,
        "normalize-contact": main_norm,
        "sqlite-loader": main_sql,
        "dataset-diff": main_diff,
        "convert": main_conv,
        "anonymize": main_anon,
        "profile": main_prof,
        "log-slice": main_log,
        "normalize-encoding": main_enc,
    }

    subcommand = argv[0]
    if subcommand in command_map:
        return command_map[subcommand](argv[1:])

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
