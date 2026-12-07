"""JSON schema validation, malformed syntax repair, and structural formatting tool."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from data_pipeline_automation.tools._privacy import sanitize_log_text

_JSONC_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"'
    r"|'(?:\\.|[^'\\])*'"
    r"|//[^\r\n]*"
    r"|/\*[\s\S]*?\*/"
)
_TRAILING_COMMA_OR_KEY_RE = re.compile(
    r'"(?:\\.|[^"\\])*"'
    r"|,\s*([\]\}])"
    r"|([{,]\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*:"
)


def _repair_json_string(text: str) -> str:
    """Repair comments, single-quoted strings, trailing commas, and unquoted keys without corrupting URLs inside strings."""

    def _pass_comments_and_quotes(match: re.Match[str]) -> str:
        tok = match.group(0)
        if tok.startswith('"'):
            return tok
        if tok.startswith("'"):
            inner = tok[1:-1].replace('\\"', '"').replace('"', '\\"')
            return f'"{inner}"'
        return ""

    cleaned = _JSONC_TOKEN_RE.sub(_pass_comments_and_quotes, text)

    def _pass_commas_and_keys(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        if match.group(2) is not None and match.group(3) is not None:
            return f'{match.group(2)}"{match.group(3)}":'
        return match.group(0)

    cleaned = _TRAILING_COMMA_OR_KEY_RE.sub(_pass_commas_and_keys, cleaned)
    cleaned = re.sub(r",\s*([\]\}])", r"\1", cleaned)
    return cleaned.strip()


def _validate_against_schema(data: Any, schema: Dict[str, Any], path: str = "") -> List[str]:
    """Basic JSON schema structural validation without external dependencies."""
    errors: List[str] = []
    expected_type = schema.get("type")

    type_map = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
        "null": type(None),
    }

    if expected_type in type_map:
        py_type = type_map[expected_type]
        if expected_type in ("integer", "number") and isinstance(data, bool):
            errors.append(f"{path or 'root'}: Expected {expected_type}, got boolean")
        elif not isinstance(data, py_type):
            errors.append(f"{path or 'root'}: Expected {expected_type}, got {type(data).__name__}")
            return errors

    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path or 'root'}: Value {data!r} not in allowed enum {schema['enum']}")

    if isinstance(data, str):
        if "minLength" in schema and len(data) < int(schema["minLength"]):
            errors.append(f"{path or 'root'}: Length {len(data)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(data) > int(schema["maxLength"]):
            errors.append(f"{path or 'root'}: Length {len(data)} > maxLength {schema['maxLength']}")
        if "pattern" in schema:
            try:
                if not re.search(str(schema["pattern"]), data):
                    errors.append(f"{path or 'root'}: Value does not match pattern {schema['pattern']!r}")
            except re.error as exc:
                errors.append(f"{path or 'root'}: Invalid schema regex pattern ({exc})")
        fmt = schema.get("format")
        if fmt == "email" and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", data):
            errors.append(f"{path or 'root'}: Value does not match email format")
        elif fmt == "uuid" and not re.match(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", data):
            errors.append(f"{path or 'root'}: Value does not match uuid format")
        elif fmt in ("ipv4", "ipv6"):
            import ipaddress
            try:
                addr = ipaddress.ip_address(data)
                if (fmt == "ipv4" and addr.version != 4) or (fmt == "ipv6" and addr.version != 6):
                    errors.append(f"{path or 'root'}: Value does not match {fmt} format")
            except ValueError:
                errors.append(f"{path or 'root'}: Value does not match {fmt} format")
    elif isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path or 'root'}: Value {data} < minimum {schema['minimum']}")
        if "maximum" in schema and data > schema["maximum"]:
            errors.append(f"{path or 'root'}: Value {data} > maximum {schema['maximum']}")

    if isinstance(data, dict):
        required = schema.get("required", [])
        for field in required:
            if field not in data:
                errors.append(f"{path or 'root'}: Missing required property '{field}'")

        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False and properties:
            for extra_key in sorted(set(data.keys()) - set(properties.keys())):
                errors.append(f"{path or 'root'}: Unexpected additional property '{extra_key}'")
        for prop, prop_schema in properties.items():
            if prop in data:
                errors.extend(
                    _validate_against_schema(
                        data[prop], prop_schema, path=f"{path}.{prop}" if path else prop
                    )
                )

    elif isinstance(data, list):
        if "minItems" in schema and len(data) < int(schema["minItems"]):
            errors.append(f"{path or 'root'}: Items {len(data)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(data) > int(schema["maxItems"]):
            errors.append(f"{path or 'root'}: Items {len(data)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems") is True:
            seen_items = set()
            for item in data:
                marker = json.dumps(item, sort_keys=True, default=str) if isinstance(item, (dict, list)) else f"{type(item).__name__}:{item!r}"
                if marker in seen_items:
                    errors.append(f"{path or 'root'}: Duplicate item violates uniqueItems constraint")
                    break
                seen_items.add(marker)
        items_schema = schema.get("items")
        if items_schema and isinstance(items_schema, dict):
            for idx, item in enumerate(data):
                errors.extend(
                    _validate_against_schema(
                        item, items_schema, path=f"{path}[{idx}]"
                    )
                )

    return errors


def execute_json_schema_validator_repair(
    input_path: str,
    schema_path: Optional[str] = None,
    repair: bool = True,
    output_path: Optional[str] = None,
    indent: int = 2,
) -> Dict[str, Any]:
    """Validate JSON data against schema with automated syntax repair and formatting.

    Args:
        input_path: Path to target JSON document.
        schema_path: Optional path to JSON schema file.
        repair: Enable automated recovery for malformed syntax.
        output_path: Optional path to write repaired/formatted JSON.
        indent: Indentation spaces for output.

    Returns:
        Structured dictionary with validation status and diagnostics.
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(sanitize_log_text(f"Input JSON file not found: {input_path}"))

    with open(input_path, mode="r", encoding="utf-8", errors="replace") as f:
        raw_content = f.read()

    data: Any = None
    was_repaired = False
    parse_error: Optional[str] = None

    try:
        data = json.loads(raw_content)
    except json.JSONDecodeError as err:
        parse_error = str(err)
        if repair:
            repaired_text = _repair_json_string(raw_content)
            try:
                data = json.loads(repaired_text)
                was_repaired = True
            except json.JSONDecodeError as err2:
                return {
                    "status": "failed",
                    "valid": False,
                    "repaired": False,
                    "error": f"JSON syntax repair failed: {err2}",
                    "original_error": parse_error,
                }
        else:
            return {
                "status": "failed",
                "valid": False,
                "repaired": False,
                "error": parse_error,
            }

    validation_errors: List[str] = []
    if schema_path and os.path.isfile(schema_path):
        with open(schema_path, mode="r", encoding="utf-8") as sf:
            schema_data = json.load(sf)
        validation_errors = _validate_against_schema(data, schema_data)

    if output_path and data is not None:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(data, out_f, indent=indent, ensure_ascii=False)

    return {
        "status": "success" if not validation_errors else "validation_error",
        "valid": len(validation_errors) == 0,
        "repaired": was_repaired,
        "validation_errors": validation_errors,
        "output_path": sanitize_log_text(output_path) if output_path else None,
        "record_type": type(data).__name__,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="JSON schema validation, malformed syntax repair, and pretty printing."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to input JSON file")
    parser.add_argument("--schema", "-s", help="Path to JSON schema file")
    parser.add_argument(
        "--no-repair",
        dest="repair",
        action="store_false",
        help="Disable auto-repair of syntax errors",
    )
    parser.add_argument("--output", "-o", help="Path to output formatted JSON file")
    parser.add_argument("--indent", type=int, default=2, help="Indentation spaces")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = execute_json_schema_validator_repair(
            input_path=args.input,
            schema_path=args.schema,
            repair=args.repair,
            output_path=args.output,
            indent=args.indent,
        )
        if result["valid"]:
            print(f"Validation successful (repaired: {result['repaired']})")
            return 0
        else:
            print(f"Validation errors: {result.get('validation_errors', [result.get('error')])}")
            return 1
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
