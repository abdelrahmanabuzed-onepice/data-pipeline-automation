"""International phone number (E.164) and email (RFC 5322) normalization and validation utility."""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from data_pipeline_automation.tools._privacy import (
    atomic_write_text,
    csv_safe_cell,
    open_safe_input_text,
    sanitize_log_text,
    validate_safe_input_path,
    validate_safe_output_path,
)

_ARABIC_DIGITS_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_BIDI_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]+")

EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$"
)

# Country code prefix defaults for common jurisdictions
COUNTRY_PREFIX_MAP = {
    "US": "1",
    "CA": "1",
    "GB": "44",
    "UK": "44",
    "EG": "20",
    "DE": "49",
    "FR": "33",
    "AU": "61",
    "IN": "91",
    "AE": "971",
    "SA": "966",
}


def normalize_email(email_str: Any) -> Dict[str, Any]:
    """Validate and normalize an email address to lowercase RFC standard format."""
    raw_in = "" if email_str is None or isinstance(email_str, bool) else str(email_str)
    clean = _BIDI_ZERO_WIDTH_RE.sub("", raw_in).strip().lower()
    valid = bool(EMAIL_REGEX.match(clean))
    domain = clean.split("@")[-1] if valid else ""
    local_part = clean.split("@")[0] if valid else ""

    # Check for throwaway/disposable patterns
    is_common_domain = domain in {
        "gmail.com",
        "yahoo.com",
        "outlook.com",
        "hotmail.com",
        "icloud.com",
        "proton.me",
        "protonmail.com",
    }

    return {
        "raw": email_str,
        "normalized": clean if valid else "",
        "valid": valid,
        "local_part": local_part,
        "domain": domain,
        "is_common_provider": is_common_domain,
    }


def normalize_phone(phone_str: Any, default_country: str = "US") -> Dict[str, Any]:
    """Normalize a phone number (including MENA trunk 0 / 00 / Arabic numerals / bidi marks) to E.164."""
    raw_in = "" if phone_str is None or isinstance(phone_str, bool) else str(phone_str)
    raw = _BIDI_ZERO_WIDTH_RE.sub("", raw_in).strip().translate(_ARABIC_DIGITS_TRANS)
    digits = re.sub(r"\D", "", raw)
    country_key = default_country.strip().upper() if isinstance(default_country, str) else "US"
    country_code = COUNTRY_PREFIX_MAP.get(country_key, "1")

    normalized = ""
    valid = False

    if raw.startswith("+"):
        if 8 <= len(digits) <= 15:
            normalized = f"+{digits}"
            valid = True
    elif raw.startswith("00") and len(digits) >= 10:
        intl = digits[2:]
        if 8 <= len(intl) <= 15:
            normalized = f"+{intl}"
            valid = True
    elif digits.startswith(country_code) and (
        len(country_code) + 10 <= len(digits) <= 15
        or (len(country_code) >= 2 and len(country_code) + 8 <= len(digits) <= 15)
    ):
        normalized = f"+{digits}"
        valid = True
    elif digits.startswith("0"):
        national = digits.lstrip("0")
        total_len = len(country_code) + len(national)
        if 7 <= len(national) <= 14 and 8 <= total_len <= 15:
            normalized = f"+{country_code}{national}"
            valid = True
    elif 8 <= len(digits) <= 15:
        normalized = f"+{country_code}{digits}"
        valid = True

    return {
        "raw": phone_str,
        "normalized": normalized if valid else "",
        "valid": valid,
        "digits_only": digits,
        "inferred_country": country_key,
    }


def execute_phone_email_normalizer(
    input_path: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    default_country: str = "US",
    output_path: Optional[str] = None,
    excel_bom: bool = False,
) -> Dict[str, Any]:
    """Execute normalization and validation across input single values or CSV batches.

    Args:
        input_path: Optional path to CSV file containing phone/email fields.
        phone: Single phone number string to normalize.
        email: Single email string to normalize.
        default_country: Default ISO country code for phone normalization.
        output_path: Optional destination CSV for batch processing.

    Returns:
        Structured dictionary containing normalization output.
    """
    if input_path is not None:
        validate_safe_input_path(input_path, field_name="input_path")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    records: List[Dict[str, Any]] = []

    if email or phone:
        item: Dict[str, Any] = {}
        if email:
            item["email"] = normalize_email(email)
        if phone:
            item["phone"] = normalize_phone(phone, default_country=default_country)
        records.append(item)

    if input_path:
        with open_safe_input_text(input_path, field_name="input_path", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or [])
            
            # Find candidate columns (skip synthetic normalized columns during idempotent re-runs)
            phone_col = next(
                (
                    c
                    for c in fieldnames
                    if c.lower() != "normalized_phone"
                    and ("phone" in c.lower() or "mobile" in c.lower() or "tel" in c.lower())
                ),
                None,
            )
            email_col = next(
                (
                    c
                    for c in fieldnames
                    if c.lower() != "normalized_email"
                    and ("email" in c.lower() or "mail" in c.lower())
                ),
                None,
            )

            batch_rows = []
            for row in reader:
                p_val = row.get(phone_col, "") if phone_col else ""
                e_val = row.get(email_col, "") if email_col else ""
                
                norm_p = normalize_phone(p_val, default_country=default_country) if p_val else {"normalized": "", "valid": False}
                norm_e = normalize_email(e_val) if e_val else {"normalized": "", "valid": False}

                row["normalized_phone"] = norm_p["normalized"]
                row["phone_valid"] = str(norm_p["valid"])
                row["normalized_email"] = norm_e["normalized"]
                row["email_valid"] = str(norm_e["valid"])
                safe_row = {
                    k: csv_safe_cell(sanitize_log_text(str(v)) if v is not None else "")
                    for k, v in row.items()
                    if k is not None
                }
                batch_rows.append(safe_row)

            if output_path:
                out_fields = list(
                    dict.fromkeys(
                        list(fieldnames) + ["normalized_phone", "phone_valid", "normalized_email", "email_valid"]
                    )
                )
                out_enc = "utf-8-sig" if excel_bom else "utf-8"
                buf = io.StringIO()
                writer = csv.DictWriter(buf, fieldnames=out_fields)
                writer.writeheader()
                writer.writerows(batch_rows)
                atomic_write_text(output_path, buf.getvalue(), encoding=out_enc, newline="")

            return {
                "status": "success",
                "batch_mode": True,
                "rows_processed": len(batch_rows),
                "output_path": sanitize_log_text(output_path) if output_path else None,
            }

    return {
        "status": "success",
        "batch_mode": False,
        "results": records,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Standardized phone (E.164) and email (RFC 5322) normalization utility."
    )
    parser.add_argument("--phone", "-p", help="Single phone number to normalize")
    parser.add_argument("--email", "-e", help="Single email address to normalize")
    parser.add_argument("--country", "-c", default="US", help="Default ISO country code (e.g. US, GB, EG)")
    parser.add_argument("--input", "-i", help="Path to batch CSV file")
    parser.add_argument("--output", "-o", help="Path to output CSV destination")
    parser.add_argument("--excel-bom", action="store_true", help="Write UTF-8-SIG BOM for Arabic Excel CSV compatibility")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = execute_phone_email_normalizer(
            input_path=args.input,
            phone=args.phone,
            email=args.email,
            default_country=args.country,
            output_path=args.output,
            excel_bom=args.excel_bom,
        )
        print(f"Result: {result['status']}")
        if not result.get("batch_mode"):
            for res in result.get("results", []):
                print(res)
        return 0
    except Exception as exc:
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
