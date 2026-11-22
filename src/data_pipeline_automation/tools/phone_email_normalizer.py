"""International phone number (E.164) and email (RFC 5322) normalization and validation utility."""

import argparse
import csv
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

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


def normalize_email(email_str: str) -> Dict[str, Any]:
    """Validate and normalize an email address to lowercase RFC standard format."""
    clean = email_str.strip().lower()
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


def normalize_phone(phone_str: str, default_country: str = "US") -> Dict[str, Any]:
    """Normalize a phone number to standard E.164 international format (+<country><number>)."""
    raw = phone_str.strip()
    digits = re.sub(r"\D", "", raw)
    country_code = COUNTRY_PREFIX_MAP.get(default_country.upper(), "1")

    normalized = ""
    valid = False

    if raw.startswith("+"):
        if 8 <= len(digits) <= 15:
            normalized = f"+{digits}"
            valid = True
    elif len(digits) == 10:
        # Default local number, attach country prefix
        normalized = f"+{country_code}{digits}"
        valid = True
    elif len(digits) == 11 and digits.startswith(country_code):
        normalized = f"+{digits}"
        valid = True
    elif 8 <= len(digits) <= 15:
        normalized = f"+{country_code}{digits}"
        valid = True

    return {
        "raw": phone_str,
        "normalized": normalized if valid else "",
        "valid": valid,
        "digits_only": digits,
        "inferred_country": default_country.upper(),
    }


def execute_phone_email_normalizer(
    input_path: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    default_country: str = "US",
    output_path: Optional[str] = None,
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
    records: List[Dict[str, Any]] = []

    if email or phone:
        item: Dict[str, Any] = {}
        if email:
            item["email"] = normalize_email(email)
        if phone:
            item["phone"] = normalize_phone(phone, default_country=default_country)
        records.append(item)

    if input_path and os.path.isfile(input_path):
        with open(input_path, mode="r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            
            # Find candidate columns
            phone_col = next((c for c in fieldnames if "phone" in c.lower() or "mobile" in c.lower() or "tel" in c.lower()), None)
            email_col = next((c for c in fieldnames if "email" in c.lower() or "mail" in c.lower()), None)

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
                batch_rows.append(row)

            if output_path and batch_rows:
                os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                out_fields = list(fieldnames) + ["normalized_phone", "phone_valid", "normalized_email", "email_valid"]
                with open(output_path, mode="w", encoding="utf-8", newline="") as out_f:
                    writer = csv.DictWriter(out_f, fieldnames=out_fields)
                    writer.writeheader()
                    writer.writerows(batch_rows)

            return {
                "status": "success",
                "batch_mode": True,
                "rows_processed": len(batch_rows),
                "output_path": output_path,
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
        )
        print(f"Result: {result['status']}")
        if not result.get("batch_mode"):
            for res in result.get("results", []):
                print(res)
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
