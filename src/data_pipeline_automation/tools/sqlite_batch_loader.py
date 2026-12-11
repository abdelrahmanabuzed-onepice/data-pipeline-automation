"""High-performance SQLite batch loader for CSV and JSON datasets with automatic schema inference and WAL configuration."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional

from data_pipeline_automation.tools._privacy import (
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    is_symlink_or_reparse,
    open_safe_input_text,
    read_safe_input_bytes,
    sanitize_log_text,
    validate_safe_input_path,
)


def _is_reparse_or_symlink(path: str) -> bool:
    return has_symlink_or_reparse_ancestor(path)


def _serialize_cell(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _infer_sql_type(values: List[str]) -> str:
    """Infer SQLite column data type from string sample values while preserving zero-padded codes."""
    non_empty = [v.strip() for v in values if v and v.strip()]
    if not non_empty:
        return "TEXT"

    # Preserve E.164 '+' phone numbers, zero-padded IDs, PINs, or ZIP codes as TEXT
    if any(
        v.startswith("+")
        or (len(v) > 1 and v.startswith("0") and v.isdigit())
        or (len(v) > 2 and v.startswith("-0") and v[1:].isdigit())
        for v in non_empty
    ):
        return "TEXT"

    is_int = True
    for v in non_empty:
        try:
            int(v)
        except ValueError:
            is_int = False
            break
    if is_int:
        return "INTEGER"

    is_float = True
    for v in non_empty:
        try:
            fval = float(v)
            if not math.isfinite(fval):
                is_float = False
                break
        except ValueError:
            is_float = False
            break
    if is_float:
        return "REAL"

    return "TEXT"


def execute_sqlite_batch_loader(
    db_path: str,
    table_name: str,
    input_path: str,
    batch_size: int = 1000,
    enable_wal: bool = True,
    drop_existing: bool = False,
) -> Dict[str, Any]:
    """Load CSV or JSON file into SQLite database with optimized bulk transactions.

    Args:
        db_path: Path to the target SQLite database file.
        table_name: Destination table name.
        input_path: Source CSV or JSON dataset path.
        batch_size: Transaction batch chunk size.
        enable_wal: Configure Write-Ahead Logging mode for concurrency.
        drop_existing: Drop target table if it already exists.

    Returns:
        Structured dictionary reporting load statistics.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be at least 1.")
    if not isinstance(table_name, str) or not table_name.strip() or has_control_chars(table_name):
        raise ValueError("table_name must be a non-empty string without control characters.")
    if db_path != ":memory:":
        if not isinstance(db_path, str) or not db_path.strip() or has_control_chars(db_path):
            raise ValueError("db_path must be a non-empty string without control characters.")
        if _is_reparse_or_symlink(db_path):
            raise ValueError(f"Refusing symlink/reparse database path: {sanitize_log_text(db_path)}")
    validate_safe_input_path(input_path, field_name="input_path")

    start_time = time.perf_counter()
    rows_to_insert: List[List[Any]] = []
    columns: List[str] = []

    # Read data from file with UTF-8-SIG BOM tolerance for Windows/Arabic CSVs and JSON
    if input_path.lower().endswith(".json"):
        raw_data = json.loads(read_safe_input_bytes(input_path, field_name="input_path").decode("utf-8-sig"))
        if isinstance(raw_data, list) and raw_data and isinstance(raw_data[0], dict):
            for item in raw_data:
                if not isinstance(item, dict):
                    raise ValueError("JSON array elements must all be JSON objects")
            columns = list(dict.fromkeys(k for item in raw_data for k in item.keys()))
            for item in raw_data:
                rows_to_insert.append([_serialize_cell(item.get(c)) for c in columns])
        elif isinstance(raw_data, dict):
            columns = list(raw_data.keys())
            rows_to_insert.append([_serialize_cell(v) for v in raw_data.values()])
        else:
            raise ValueError("JSON file must contain an array of objects or an object")
    else:
        with open_safe_input_text(input_path, field_name="input_path", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                raise ValueError("Empty CSV file")
            columns = [c.strip() for c in header]
            for r in reader:
                if len(r) < len(columns):
                    r = r + [""] * (len(columns) - len(r))
                rows_to_insert.append(r[:len(columns)])

    # Ensure valid SQLite identifiers
    safe_table = "".join(c for c in table_name if c.isalnum() or c == "_")
    if not safe_table or safe_table[0].isdigit():
        safe_table = f"t_{safe_table or 'records'}"
    safe_columns = []
    seen_cols = set()
    for i, col in enumerate(columns):
        cleaned = "".join(c for c in col if c.isalnum() or c == "_") or f"col_{i}"
        if cleaned[0].isdigit():
            cleaned = f"col_{i}_{cleaned}"
        base_col = cleaned
        suffix = 2
        while cleaned in seen_cols:
            cleaned = f"{base_col}_{suffix}"
            suffix += 1
        seen_cols.add(cleaned)
        safe_columns.append(cleaned)

    # Infer column types using up to 100 sample rows
    sample_size = min(len(rows_to_insert), 100)
    col_defs = []
    for idx, col in enumerate(safe_columns):
        sample_vals = [str(r[idx]) for r in rows_to_insert[:sample_size] if idx < len(r) and r[idx] is not None]
        col_type = _infer_sql_type(sample_vals)
        col_defs.append(f'"{col}" {col_type}')

    if db_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
        if _is_reparse_or_symlink(db_path):
            raise ValueError(f"Refusing symlink/reparse database path: {sanitize_log_text(db_path)}")
    conn = sqlite3.connect(db_path, timeout=30.0)
    cursor = conn.cursor()

    try:
        cursor.execute("PRAGMA busy_timeout = 30000;")
        if enable_wal:
            cursor.execute("PRAGMA journal_mode = WAL;")
            cursor.execute("PRAGMA synchronous = NORMAL;")

        with conn:
            if drop_existing:
                cursor.execute(f'DROP TABLE IF EXISTS "{safe_table}"')

            create_sql = f'CREATE TABLE IF NOT EXISTS "{safe_table}" ({", ".join(col_defs)});'
            cursor.execute(create_sql)

            placeholders = ", ".join(["?"] * len(safe_columns))
            quoted_cols = ", ".join([f'"{c}"' for c in safe_columns])
            insert_sql = f'INSERT INTO "{safe_table}" ({quoted_cols}) VALUES ({placeholders})'

            total_rows = len(rows_to_insert)
            for i in range(0, total_rows, batch_size):
                chunk = rows_to_insert[i : i + batch_size]
                cursor.executemany(insert_sql, chunk)
    finally:
        conn.close()

    elapsed = time.perf_counter() - start_time
    return {
        "status": "success",
        "database": sanitize_log_text(db_path),
        "table": safe_table,
        "rows_inserted": len(rows_to_insert),
        "columns": safe_columns,
        "wal_enabled": enable_wal,
        "duration_seconds": round(elapsed, 4),
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="High-performance SQLite batch loader for CSV and JSON datasets."
    )
    parser.add_argument("--db", "-d", required=True, help="Destination SQLite database file")
    parser.add_argument("--table", "-t", required=True, help="Target table name")
    parser.add_argument("--input", "-i", required=True, help="Source CSV or JSON file")
    parser.add_argument("--batch-size", "-b", type=int, default=1000, help="Batch chunk size")
    parser.add_argument("--no-wal", dest="enable_wal", action="store_false", help="Disable WAL mode")
    parser.add_argument("--drop", action="store_true", help="Drop existing table before load")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_sqlite_batch_loader(
            db_path=args.db,
            table_name=args.table,
            input_path=args.input,
            batch_size=args.batch_size,
            enable_wal=args.enable_wal,
            drop_existing=args.drop,
        )
        print(f"Loaded {res['rows_inserted']} rows into table '{res['table']}' in {res['duration_seconds']}s")
        return 0
    except Exception as exc:
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
