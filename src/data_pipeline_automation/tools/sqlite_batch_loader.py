"""High-performance SQLite batch loader for CSV and JSON datasets with automatic schema inference and WAL configuration."""

import argparse
import csv
import json
import os
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional, Tuple


def _infer_sql_type(values: List[str]) -> str:
    """Infer SQLite column data type from string sample values."""
    non_empty = [v.strip() for v in values if v and v.strip()]
    if not non_empty:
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
            float(v)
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
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    start_time = time.perf_counter()
    rows_to_insert: List[List[Any]] = []
    columns: List[str] = []

    # Read data from file
    if input_path.endswith(".json"):
        with open(input_path, mode="r", encoding="utf-8") as jf:
            raw_data = json.load(jf)
            if isinstance(raw_data, list) and raw_data and isinstance(raw_data[0], dict):
                columns = list(raw_data[0].keys())
                for item in raw_data:
                    rows_to_insert.append([item.get(c) for c in columns])
            elif isinstance(raw_data, dict):
                columns = list(raw_data.keys())
                rows_to_insert.append(list(raw_data.values()))
            else:
                raise ValueError("JSON file must contain an array of objects or an object")
    else:
        with open(input_path, mode="r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                raise ValueError("Empty CSV file")
            columns = [c.strip() for c in header]
            for r in reader:
                # Pad short rows
                if len(r) < len(columns):
                    r = r + [""] * (len(columns) - len(r))
                rows_to_insert.append(r[:len(columns)])

    # Ensure valid SQLite identifiers
    safe_table = "".join(c for c in table_name if c.isalnum() or c == "_")
    safe_columns = ["".join(c for c in col if c.isalnum() or c == "_") or f"col_{i}" for i, col in enumerate(columns)]

    # Infer column types using up to 100 sample rows
    sample_size = min(len(rows_to_insert), 100)
    col_defs = []
    for idx, col in enumerate(safe_columns):
        sample_vals = [str(r[idx]) for r in rows_to_insert[:sample_size] if idx < len(r)]
        col_type = _infer_sql_type(sample_vals)
        col_defs.append(f'"{col}" {col_type}')

    os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        if enable_wal:
            cursor.execute("PRAGMA journal_mode = WAL;")
            cursor.execute("PRAGMA synchronous = NORMAL;")

        if drop_existing:
            cursor.execute(f'DROP TABLE IF EXISTS "{safe_table}"')

        create_sql = f'CREATE TABLE IF NOT EXISTS "{safe_table}" ({", ".join(col_defs)});'
        cursor.execute(create_sql)

        placeholders = ", ".join(["?"] * len(safe_columns))
        insert_sql = f'INSERT INTO "{safe_table}" ({", ".join([f"{c}" for c in safe_columns])}) VALUES ({placeholders})'

        # Batch execution
        total_rows = len(rows_to_insert)
        for i in range(0, total_rows, batch_size):
            chunk = rows_to_insert[i : i + batch_size]
            cursor.executemany(insert_sql, chunk)
            conn.commit()

    finally:
        conn.close()

    elapsed = time.perf_counter() - start_time
    return {
        "status": "success",
        "database": db_path,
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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
