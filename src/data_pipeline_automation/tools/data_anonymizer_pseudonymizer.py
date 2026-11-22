"""PII data sanitization, masking, and cryptographic pseudonymization utility."""

import argparse
import csv
import hashlib
import json
import os
import sys
from typing import Any, Dict, List, Optional


def _anonymize_val(val: str, method: str, salt: str) -> str:
    """Apply masking, hashing, or redaction to a given sensitive string value."""
    if not val:
        return ""
    val_str = str(val).strip()

    if method == "hash":
        salted = f"{salt}:{val_str}".encode("utf-8")
        return hashlib.sha256(salted).hexdigest()[:16]

    elif method == "mask":
        if "@" in val_str:
            # Email masking: j***@example.com
            parts = val_str.split("@", 1)
            name, domain = parts[0], parts[1]
            if len(name) <= 2:
                masked_name = name[0] + "*"
            else:
                masked_name = name[0] + "*" * (len(name) - 2) + name[-1]
            return f"{masked_name}@{domain}"
        else:
            # General string/phone masking: keep first and last chars
            if len(val_str) <= 4:
                return "*" * len(val_str)
            return val_str[:2] + "*" * (len(val_str) - 4) + val_str[-2:]

    elif method == "redact":
        return "[REDACTED]"

    return val_str


def execute_data_anonymizer_pseudonymizer(
    input_path: str,
    fields: List[str],
    salt: str = "pipeline_salt",
    method: str = "hash",
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Sanitize sensitive fields within CSV or JSON records.

    Args:
        input_path: Path to dataset containing PII.
        fields: Column or key names to sanitize.
        salt: Secret cryptographic salt for hashing.
        method: Sanitization mode ('hash', 'mask', 'redact').
        output_path: Optional path to write sanitized output dataset.

    Returns:
        Structured execution summary with record counts.
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    field_set = {f.strip() for f in fields}
    rows_processed = 0

    if input_path.endswith(".json"):
        with open(input_path, mode="r", encoding="utf-8") as f:
            data = json.load(f)

        def sanitize_item(obj: Any) -> Any:
            nonlocal rows_processed
            if isinstance(obj, dict):
                rows_processed += 1
                new_d = {}
                for k, v in obj.items():
                    if k in field_set:
                        new_d[k] = _anonymize_val(str(v), method, salt)
                    else:
                        new_d[k] = sanitize_item(v) if isinstance(v, (dict, list)) else v
                return new_d
            elif isinstance(obj, list):
                return [sanitize_item(x) for x in obj]
            return obj

        sanitized_data = sanitize_item(data)
        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
            with open(output_path, mode="w", encoding="utf-8") as out_f:
                json.dump(sanitized_data, out_f, indent=2)

    else:
        with open(input_path, mode="r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            sanitized_rows = []
            for row in reader:
                rows_processed += 1
                for k in fieldnames:
                    if k in field_set and row.get(k):
                        row[k] = _anonymize_val(row[k], method, salt)
                sanitized_rows.append(row)

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
            with open(output_path, mode="w", encoding="utf-8", newline="") as out_f:
                writer = csv.DictWriter(out_f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(sanitized_rows)

    return {
        "status": "success",
        "input_path": input_path,
        "output_path": output_path,
        "method": method,
        "fields_sanitized": list(field_set),
        "records_processed": rows_processed,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="PII data sanitization, masking, and cryptographic pseudonymization utility."
    )
    parser.add_argument("--input", "-i", required=True, help="Input CSV or JSON dataset path")
    parser.add_argument("--fields", "-f", nargs="+", required=True, help="Field names to anonymize")
    parser.add_argument("--salt", "-s", default="pipeline_salt", help="Cryptographic salt for hashing")
    parser.add_argument(
        "--method",
        "-m",
        choices=["hash", "mask", "redact"],
        default="hash",
        help="Sanitization strategy",
    )
    parser.add_argument("--output", "-o", help="Output sanitized dataset destination")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_data_anonymizer_pseudonymizer(
            input_path=args.input,
            fields=args.fields,
            salt=args.salt,
            method=args.method,
            output_path=args.output,
        )
        print(f"Sanitized {res['records_processed']} records across fields: {', '.join(res['fields_sanitized'])}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
