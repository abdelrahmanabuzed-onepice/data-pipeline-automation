"""Text encoding detector and normalizer converting legacy encodings and BOMs to clean UTF-8."""

import argparse
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

ENCODING_CANDIDATES = [
    "utf-8-sig",
    "utf-8",
    "windows-1252",
    "iso-8859-1",
    "windows-1256",
    "utf-16",
    "latin-1",
]


def _detect_encoding(raw_bytes: bytes) -> Tuple[str, float]:
    """Identify the most probable encoding from raw binary buffer."""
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

    # Test remaining candidates
    for enc in ENCODING_CANDIDATES:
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
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    with open(input_path, mode="rb") as f:
        raw_bytes = f.read()

    detected_enc, confidence = _detect_encoding(raw_bytes)
    decoded_text = raw_bytes.decode(detected_enc, errors="replace")

    if normalize_newlines:
        decoded_text = decoded_text.replace("\r\n", "\n").replace("\r", "\n")

    encoded_output = decoded_text.encode(target_encoding)

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="wb") as out_f:
            out_f.write(encoded_output)

    return {
        "status": "success",
        "input_path": input_path,
        "output_path": output_path,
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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
