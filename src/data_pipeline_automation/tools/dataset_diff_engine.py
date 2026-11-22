"""Deterministic dataset version comparison and differential reporting engine."""

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, List, Optional, Set, Tuple


def _load_records(path: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Load dataset records from CSV or JSON file."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")

    if path.endswith(".json"):
        with open(path, mode="r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list) and data and isinstance(data[0], dict):
                cols = list(data[0].keys())
                return cols, data
            elif isinstance(data, dict):
                return list(data.keys()), [data]
            return [], []
    else:
        with open(path, mode="r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            cols = reader.fieldnames or []
            return list(cols), list(reader)


def execute_dataset_diff_engine(
    file_a: str,
    file_b: str,
    key_column: Optional[str] = None,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Compare two tabular datasets and identify added, deleted, and modified records.

    Args:
        file_a: Path to baseline dataset version.
        file_b: Path to updated dataset version.
        key_column: Optional primary key column name for entity alignment.
        output_path: Optional JSON destination to store differential report.

    Returns:
        Structured diff summary including row and column level delta counts.
    """
    cols_a, records_a = _load_records(file_a)
    cols_b, records_b = _load_records(file_b)

    all_cols = sorted(list(set(cols_a).union(set(cols_b))))
    added_cols = [c for c in cols_b if c not in cols_a]
    removed_cols = [c for c in cols_a if c not in cols_b]

    added_rows: List[Dict[str, Any]] = []
    removed_rows: List[Dict[str, Any]] = []
    modified_rows: List[Dict[str, Any]] = []
    unchanged_count = 0

    if key_column:
        map_a = {str(r.get(key_column)): r for r in records_a if r.get(key_column) is not None}
        map_b = {str(r.get(key_column)): r for r in records_b if r.get(key_column) is not None}

        keys_a = set(map_a.keys())
        keys_b = set(map_b.keys())

        # Removed
        for k in keys_a - keys_b:
            removed_rows.append(map_a[k])

        # Added
        for k in keys_b - keys_a:
            added_rows.append(map_b[k])

        # Common keys
        for k in keys_a.intersection(keys_b):
            row_a = map_a[k]
            row_b = map_b[k]
            col_diffs = {}
            for col in all_cols:
                val_a = row_a.get(col)
                val_b = row_b.get(col)
                if val_a != val_b:
                    col_diffs[col] = {"from": val_a, "to": val_b}

            if col_diffs:
                modified_rows.append({
                    "key": k,
                    "changes": col_diffs,
                })
            else:
                unchanged_count += 1
    else:
        # Comparison by row content hashing/stringification
        set_a = [json.dumps(r, sort_keys=True) for r in records_a]
        set_b = [json.dumps(r, sort_keys=True) for r in records_b]

        counter_a: Dict[str, int] = {}
        for item in set_a:
            counter_a[item] = counter_a.get(item, 0) + 1

        counter_b: Dict[str, int] = {}
        for item in set_b:
            counter_b[item] = counter_b.get(item, 0) + 1

        for item, count_a in counter_a.items():
            count_b = counter_b.get(item, 0)
            if count_a > count_b:
                for _ in range(count_a - count_b):
                    removed_rows.append(json.loads(item))
            elif count_a == count_b:
                unchanged_count += count_a

        for item, count_b in counter_b.items():
            count_a = counter_a.get(item, 0)
            if count_b > count_a:
                for _ in range(count_b - count_a):
                    added_rows.append(json.loads(item))

    result = {
        "status": "success",
        "baseline_file": file_a,
        "updated_file": file_b,
        "key_column": key_column,
        "baseline_rows": len(records_a),
        "updated_rows": len(records_b),
        "added_rows_count": len(added_rows),
        "removed_rows_count": len(removed_rows),
        "modified_rows_count": len(modified_rows),
        "unchanged_rows_count": unchanged_count,
        "added_columns": added_cols,
        "removed_columns": removed_cols,
        "sample_added": added_rows[:5],
        "sample_removed": removed_rows[:5],
        "sample_modified": modified_rows[:5],
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Deterministic dataset version comparison and differential reporting engine."
    )
    parser.add_argument("--file-a", "-a", required=True, help="Baseline dataset (CSV or JSON)")
    parser.add_argument("--file-b", "-b", required=True, help="Updated dataset (CSV or JSON)")
    parser.add_argument("--key-column", "-k", help="Primary key column for entity tracking")
    parser.add_argument("--output", "-o", help="Path to write JSON diff report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_dataset_diff_engine(
            file_a=args.file_a,
            file_b=args.file_b,
            key_column=args.key_column,
            output_path=args.output,
        )
        print(f"Diff summary: +{res['added_rows_count']} added, -{res['removed_rows_count']} removed, ~{res['modified_rows_count']} modified, ={res['unchanged_rows_count']} unchanged")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
