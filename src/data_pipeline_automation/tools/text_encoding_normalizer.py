"""Text encoding detector and normalizer converting legacy encodings and BOMs to clean UTF-8."""

import argparse
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

from data_pipeline_automation.tools._privacy import (
    atomic_write_bytes,
    has_control_chars,
    read_safe_input_bytes,
    sanitize_log_text,
    validate_safe_output_path,
)

ENCODING_CANDIDATES = [
    "utf-8-sig",
    "utf-8",
    "windows-1256",
    "windows-1252",
    "iso-8859-1",
    "utf-16",
    "latin-1",
]


def _count_arabic_letters(text: str) -> int:
    """Count genuine Arabic codepoints produced when decoding candidate legacy encodings."""
    return sum(1 for ch in text if ("\u0621" <= ch <= "\u064a") or ("\u0660" <= ch <= "\u0669"))


def _detect_encoding(raw_bytes: bytes) -> Tuple[str, float]:
    """Identify the most probable encoding from raw binary buffer, prioritizing UTF-8 and Arabic CP1256."""
    # Check for explicit byte order marks
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", 1.0
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        return "utf-16", 1.0

    # Try strict UTF-8
    try:
        raw_bytes.decode("utf-8")
        return "utf-8", 1.0
    except UnicodeDecodeError:
        pass

    # Detect Arabic Windows-1256 before Western Windows-1252/ISO-8859-1 swallows high bytes as mojibake
    if any(b >= 0x80 for b in raw_bytes):
        try:
            cp1256_text = raw_bytes.decode("windows-1256")
            cp1252_ok = True
            try:
                raw_bytes.decode("windows-1252")
            except UnicodeDecodeError:
                cp1252_ok = False
            if _count_arabic_letters(cp1256_text) >= 2 or not cp1252_ok:
                return "windows-1256", 0.9
        except UnicodeDecodeError:
            pass

    # Test remaining candidates
    for enc in ("windows-1252", "iso-8859-1", "utf-16", "latin-1"):
        try:
            raw_bytes.decode(enc)
            return enc, 0.8
        except (UnicodeDecodeError, LookupError):
            continue

    return "latin-1", 0.5


def execute_text_encoding_normalizer(
    input_path: str,
    output_path: Optional[str] = None,
    target_encoding: str = "utf-8",
    normalize_newlines: bool = True,
) -> Dict[str, Any]:
    """Detect source encoding and convert text file cleanly to standard target encoding.

    Args:
        input_path: Path to target text file.
        output_path: Optional destination path (overwrites in-place if None and requested).
        target_encoding: Output encoding (default utf-8).
        normalize_newlines: Standardize CRLF/CR to Unix LF.

    Returns:
        Structured dictionary reporting detected encoding and byte counts.
    """
    if not isinstance(target_encoding, str) or not target_encoding.strip() or has_control_chars(target_encoding):
        raise ValueError("Invalid target_encoding.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")
    raw_bytes = read_safe_input_bytes(input_path, field_name="input_path")

    detected_enc, confidence = _detect_encoding(raw_bytes)
    decoded_text = raw_bytes.decode(detected_enc, errors="replace")

    if normalize_newlines:
        decoded_text = decoded_text.replace("\r\n", "\n").replace("\r", "\n")

    encoded_output = decoded_text.encode(target_encoding)

    if output_path:
        atomic_write_bytes(output_path, encoded_output)

    return {
        "status": "success",
        "input_path": sanitize_log_text(input_path),
        "output_path": sanitize_log_text(output_path) if output_path else None,
        "detected_encoding": detected_enc,
        "confidence": confidence,
        "target_encoding": target_encoding,
        "original_bytes": len(raw_bytes),
        "normalized_bytes": len(encoded_output),
        "newlines_normalized": normalize_newlines,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Text encoding detector and normalizer converting legacy encodings to clean UTF-8."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to input text file")
    parser.add_argument("--output", "-o", help="Path to write converted text file")
    parser.add_argument("--target-encoding", "-t", default="utf-8", help="Target output encoding")
    parser.add_argument(
        "--keep-newlines",
        dest="normalize_newlines",
        action="store_false",
        help="Do not normalize CRLF line endings to LF",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_text_encoding_normalizer(
            input_path=args.input,
            output_path=args.output,
            target_encoding=args.target_encoding,
            normalize_newlines=args.normalize_newlines,
        )
        print(f"Normalized {res['input_path']} ({res['detected_encoding']} -> {res['target_encoding']}, {res['normalized_bytes']} bytes)")
        return 0
    except Exception as exc:
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
