"""Structured log parser and slicer converting unstructured server and application logs into tabular datasets."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

from data_pipeline_automation.tools._privacy import csv_safe_cell, sanitize_log_text

# Standard web server log formats
LOG_PATTERNS = {
    # 127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /apache_pb.gif HTTP/1.0" 200 2326
    "common": re.compile(
        r'^(?P<client_ip>\S+)\s+\S+\s+(?P<user>\S+)\s+\[(?P<timestamp>[^\]]+)\]\s+"(?P<method>\S+)\s+(?P<path>\S+)\s+(?P<protocol>[^"]+)"\s+(?P<status>\d{3})\s+(?P<size>\S+)'
    ),
    # Common format + Referer + User-Agent
    "combined": re.compile(
        r'^(?P<client_ip>\S+)\s+\S+\s+(?P<user>\S+)\s+\[(?P<timestamp>[^\]]+)\]\s+"(?P<method>\S+)\s+(?P<path>\S+)\s+(?P<protocol>[^"]+)"\s+(?P<status>\d{3})\s+(?P<size>\S+)\s+"(?P<referrer>[^"]*)"\s+"(?P<user_agent>[^"]*)"'
    ),
    # Oct 11 22:14:15 myhost su[2304]: 'su root' failed for lonvick on /dev/pts/8
    "syslog": re.compile(
        r'^(?P<timestamp>[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2})\s+(?P<hostname>\S+)\s+(?P<process>[^:\[]+)(?:\[(?P<pid>\d+)\])?:\s+(?P<message>.*)$'
    ),
}


def execute_log_regex_slicer(
    log_path: str,
    format_type: str = "common",
    custom_regex: Optional[str] = None,
    output_path: Optional[str] = None,
    max_lines: Optional[int] = None,
    redact_ips: bool = True,
) -> Dict[str, Any]:
    """Parse unstructured log lines into structured dictionaries using compiled regex patterns.

    Args:
        log_path: Path to log file.
        format_type: Built-in format ('common', 'combined', 'syslog', 'custom').
        custom_regex: Custom regular expression with named capture groups.
        output_path: Optional destination to write JSON or CSV output.
        max_lines: Optional cap on lines to process.

    Returns:
        Structured summary with parsed record metrics.
    """
    if not os.path.isfile(log_path):
        raise FileNotFoundError(f"Log file not found: {log_path}")

    if custom_regex:
        pattern = re.compile(custom_regex)
    else:
        pattern = LOG_PATTERNS.get(format_type.lower())
        if not pattern:
            raise ValueError(f"Unknown format type: {format_type}. Valid: {list(LOG_PATTERNS.keys())}")

    parsed_records: List[Dict[str, Any]] = []
    failed_lines_count = 0
    total_lines = 0

    with open(log_path, mode="r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line_str = line.strip()
            if not line_str:
                continue
            total_lines += 1

            match = pattern.search(line_str)
            if match:
                record = {
                    k: (sanitize_log_text(v, redact_ips=redact_ips) if isinstance(v, str) else v)
                    for k, v in match.groupdict().items()
                }
                parsed_records.append(record)
            else:
                failed_lines_count += 1

            if max_lines and total_lines >= max_lines:
                break

    if output_path and parsed_records:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        if output_path.endswith(".csv"):
            keys = list(parsed_records[0].keys())
            safe_rows = [{k: csv_safe_cell(r.get(k)) for k in keys} for r in parsed_records]
            with open(output_path, mode="w", encoding="utf-8", newline="") as out_f:
                writer = csv.DictWriter(out_f, fieldnames=keys)
                writer.writeheader()
                writer.writerows(safe_rows)
        else:
            with open(output_path, mode="w", encoding="utf-8") as out_f:
                json.dump(parsed_records, out_f, indent=2)

    return {
        "status": "success",
        "log_path": log_path,
        "format_type": format_type if not custom_regex else "custom",
        "total_lines": total_lines,
        "parsed_count": len(parsed_records),
        "failed_count": failed_lines_count,
        "success_rate_percent": round((len(parsed_records) / total_lines * 100) if total_lines > 0 else 0.0, 2),
        "sample_records": parsed_records[:3],
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Structured log parser and slicer converting unstructured logs into tabular datasets."
    )
    parser.add_argument("--log-path", "-l", required=True, help="Path to input log file")
    parser.add_argument(
        "--format",
        "-f",
        choices=["common", "combined", "syslog"],
        default="common",
        help="Predefined log pattern",
    )
    parser.add_argument("--regex", "-r", help="Custom regex pattern with named capture groups (?P<name>...)")
    parser.add_argument("--output", "-o", help="Path to write structured JSON or CSV output")
    parser.add_argument("--max-lines", "-m", type=int, help="Maximum log lines to parse")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_log_regex_slicer(
            log_path=args.log_path,
            format_type=args.format,
            custom_regex=args.regex,
            output_path=args.output,
            max_lines=args.max_lines,
        )
        print(f"Parsed {res['parsed_count']}/{res['total_lines']} lines ({res['success_rate_percent']}% success)")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
