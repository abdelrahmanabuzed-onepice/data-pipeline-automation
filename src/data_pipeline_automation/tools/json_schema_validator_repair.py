"""JSON schema validation, malformed syntax repair, and structural formatting tool."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from data_pipeline_automation.tools._privacy import (
    atomic_write_text,
    read_safe_input_bytes,
    sanitize_log_text,
    validate_safe_output_path,
)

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
            inner = tok[1:-1].replace("\\'", "'").replace('\\"', '"').replace('"', '\\"')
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


def _enum_contains(val: Any, allowed: List[Any]) -> bool:
    """Compare JSON enum values strictly separating Python bool from int/float."""
    val_is_bool = isinstance(val, bool)
    for opt in allowed:
        if isinstance(opt, bool) != val_is_bool:
            continue
        if val == opt:
            return True
    return False


def _matches_json_type(data: Any, type_name: Any, type_map: Dict[str, Any]) -> bool:
    """Return True if *data* satisfies a JSON Schema scalar type name without conflating bool with int/float."""
    if not isinstance(type_name, str) or type_name not in type_map:
        return False
    if type_name in ("integer", "number") and isinstance(data, bool):
        return False
    return isinstance(data, type_map[type_name])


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

    got_name = "boolean" if isinstance(data, bool) else type(data).__name__
    if isinstance(expected_type, list):
        if not any(_matches_json_type(data, t, type_map) for t in expected_type):
            errors.append(f"{path or 'root'}: Expected {expected_type}, got {got_name}")
            return errors
    elif isinstance(expected_type, str) and expected_type in type_map:
        if not _matches_json_type(data, expected_type, type_map):
            errors.append(f"{path or 'root'}: Expected {expected_type}, got {got_name}")
            return errors

    if "const" in schema and not _enum_contains(data, [schema["const"]]):
        errors.append(f"{path or 'root'}: Value {data!r} does not match const {schema['const']!r}")

    if "enum" in schema and not _enum_contains(data, schema["enum"]):
        errors.append(f"{path or 'root'}: Value {data!r} not in allowed enum {schema['enum']}")

    if isinstance(data, str):
        if "minLength" in schema and not isinstance(schema["minLength"], bool) and len(data) < int(schema["minLength"]):
            errors.append(f"{path or 'root'}: Length {len(data)} < minLength {schema['minLength']}")
        if "maxLength" in schema and not isinstance(schema["maxLength"], bool) and len(data) > int(schema["maxLength"]):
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
        if not math.isfinite(data):
            errors.append(f"{path or 'root'}: Non-finite numeric value {data!r} is invalid in JSON")
        else:
            min_v = schema.get("minimum")
            if min_v is not None and not isinstance(min_v, bool) and data < min_v:
                errors.append(f"{path or 'root'}: Value {data} < minimum {min_v}")
            max_v = schema.get("maximum")
            if max_v is not None and not isinstance(max_v, bool) and data > max_v:
                errors.append(f"{path or 'root'}: Value {data} > maximum {max_v}")
            ex_min = schema.get("exclusiveMinimum")
            if isinstance(ex_min, (int, float)) and not isinstance(ex_min, bool) and data <= ex_min:
                errors.append(f"{path or 'root'}: Value {data} <= exclusiveMinimum {ex_min}")
            ex_max = schema.get("exclusiveMaximum")
            if isinstance(ex_max, (int, float)) and not isinstance(ex_max, bool) and data >= ex_max:
                errors.append(f"{path or 'root'}: Value {data} >= exclusiveMaximum {ex_max}")

    if isinstance(data, dict):
        required = schema.get("required", [])
        for field in required:
            if field not in data:
                errors.append(f"{path or 'root'}: Missing required property '{field}'")

        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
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
        if "minItems" in schema and not isinstance(schema["minItems"], bool) and len(data) < int(schema["minItems"]):
            errors.append(f"{path or 'root'}: Items {len(data)} < minItems {schema['minItems']}")
        if "maxItems" in schema and not isinstance(schema["maxItems"], bool) and len(data) > int(schema["maxItems"]):
            errors.append(f"{path or 'root'}: Items {len(data)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems") is True:
            seen_items = set()
            for item in data:
                marker = json.dumps(item, sort_keys=True, ensure_ascii=False, default=str) if isinstance(item, (dict, list)) else f"{type(item).__name__}:{item!r}"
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
    if isinstance(indent, bool) or not isinstance(indent, int) or indent < 0:
        raise ValueError("indent must be a non-negative integer.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    raw_content = read_safe_input_bytes(input_path, field_name="input_path").decode("utf-8-sig", errors="replace")

    data: Any = None
    was_repaired = False
    parse_error: Optional[str] = None

    try:
        data = json.loads(raw_content)
    except json.JSONDecodeError as err:
        parse_error = sanitize_log_text(str(err))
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
                    "error": sanitize_log_text(f"JSON syntax repair failed: {err2}"),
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
    if schema_path:
        schema_data = json.loads(read_safe_input_bytes(schema_path, field_name="schema_path").decode("utf-8-sig"))
        if not isinstance(schema_data, dict):
            raise ValueError("Schema document must be a JSON object.")
        validation_errors = _validate_against_schema(data, schema_data)

    if output_path and data is not None:
        atomic_write_text(
            output_path,
            json.dumps(data, indent=indent, ensure_ascii=False),
            encoding="utf-8",
            newline="",
        )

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
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
