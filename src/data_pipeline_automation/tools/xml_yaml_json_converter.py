"""Bi-directional data interchange converter between XML, YAML, and JSON structures."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Union

from data_pipeline_automation.tools._privacy import (
    atomic_write_text,
    has_control_chars,
    read_safe_input_text,
    sanitize_log_text,
    validate_safe_input_path,
    validate_safe_output_path,
)

_XML_DTD_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY|ELEMENT|ATTLIST|NOTATION)\b", re.IGNORECASE)


def _safe_parse_xml(xml_text: str) -> ET.Element:
    """Parse XML safely while blocking external DTD/ENTITY declarations (XXE defense)."""
    if "\x00" in (xml_text or ""):
        raise ValueError("Malformed XML payload: NUL byte rejected.")
    cleaned = (xml_text or "").lstrip("\ufeff").strip()
    if _XML_DTD_RE.search(cleaned):
        raise ValueError("XML DTD/ENTITY declarations are rejected to prevent XXE/entity expansion.")
    try:
        import defusedxml.ElementTree as DET  # type: ignore
        return DET.fromstring(cleaned)
    except ImportError:
        return ET.fromstring(cleaned)


def _parse_simple_yaml(text: str) -> Any:
    """Lightweight native YAML parser for basic nested key-value pairs, lists, and primitives."""
    text = (text or "").lstrip("\ufeff")
    try:
        import yaml
        return yaml.safe_load(text)
    except ImportError:
        pass

    # Standard-library fallback parser for indented key-value mappings
    lines = [line.rstrip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    if not lines:
        return {}

    # Recursive indentation-based parse
    def parse_block(line_indices: List[int]) -> Any:
        if not line_indices:
            return {}

        first_line = lines[line_indices[0]]
        is_list = first_line.lstrip().startswith("- ")
        base_indent = len(first_line) - len(first_line.lstrip())

        if is_list:
            items = []
            current_group: List[int] = []
            for idx in line_indices:
                line = lines[idx]
                indent = len(line) - len(line.lstrip())
                if indent == base_indent and line.lstrip().startswith("- "):
                    if current_group:
                        items.append(parse_item(current_group))
                        current_group = []
                current_group.append(idx)
            if current_group:
                items.append(parse_item(current_group))
            return items
        else:
            obj: Dict[str, Any] = {}
            current_key = None
            current_group = []
            for idx in line_indices:
                line = lines[idx]
                indent = len(line) - len(line.lstrip())
                if indent == base_indent and ":" in line:
                    if current_key:
                        obj[current_key] = parse_item(current_group)
                        current_group = []
                    parts = line.strip().split(":", 1)
                    current_key = parts[0].strip()
                    val = parts[1].strip()
                    if val and not (val.startswith(('"', "'")) and val.endswith(('"', "'"))):
                        val = re.sub(r"\s+#.*$", "", val).strip()
                    if val:
                        obj[current_key] = _cast_primitive(val)
                        current_key = None
                    else:
                        current_group = []
                else:
                    if current_key:
                        current_group.append(idx)
            if current_key:
                obj[current_key] = parse_item(current_group)
            return obj

    def parse_item(group: List[int]) -> Any:
        if not group:
            return None
        head = lines[group[0]].strip()
        if head.startswith("- "):
            rem = head[2:].strip()
            if not group[1:] and rem:
                return _cast_primitive(rem)
            rest = [lines[group[0]][len(lines[group[0]]) - len(head) + 2:]] + [lines[i] for i in group[1:]]
            # sub-parse
            temp_lines = [r for r in rest if r.strip()]
            return _parse_simple_yaml("\n".join(temp_lines))
        return parse_block(group)

    return parse_block(list(range(len(lines))))


def _cast_primitive(val: str) -> Any:
    """Cast string value to numeric, boolean, null, or string."""
    val = val.strip()
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.lower() in ("null", "~"):
        return None
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    try:
        return int(val)
    except ValueError:
        pass
    try:
        fval = float(val)
        if math.isfinite(fval):
            return fval
    except ValueError:
        pass
    return val


def _dump_simple_yaml(data: Any, indent: int = 0) -> str:
    """Lightweight native YAML emitter."""
    try:
        import yaml
        return yaml.dump(data, sort_keys=False, default_flow_style=False, allow_unicode=True)
    except ImportError:
        pass

    spacing = " " * indent
    if isinstance(data, dict):
        lines = []
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{spacing}{k}:")
                lines.append(_dump_simple_yaml(v, indent + 2))
            else:
                lines.append(f"{spacing}{k}: {_format_yaml_val(v)}")
        return "\n".join(lines)
    elif isinstance(data, list):
        lines = []
        for item in data:
            if isinstance(item, (dict, list)):
                lines.append(f"{spacing}-")
                lines.append(_dump_simple_yaml(item, indent + 2))
            else:
                lines.append(f"{spacing}- {_format_yaml_val(item)}")
        return "\n".join(lines)
    else:
        return f"{spacing}{_format_yaml_val(data)}"


def _format_yaml_val(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return str(val) if math.isfinite(val) else f'"{val}"'
    s = str(val)
    if (
        not s
        or s != s.strip()
        or s.lower() in ("true", "false", "null", "~", "yes", "no", "on", "off", "y", "n", "nan", "inf", "-inf", "+inf")
        or any(c in s for c in ':#[]{},"\n\r\t')
        or s[0] in "-?!+"
        or (len(s) > 1 and s.startswith("0") and s.isdigit())
    ):
        escaped = (
            s.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\r", "\\r")
            .replace("\n", "\\n")
            .replace("\t", "\\t")
        )
        return f'"{escaped}"'
    return s


def _xml_local_name(tag: Any) -> str:
    """Strip Clark-notation XML namespace URI prefixes while preserving local names."""
    s = str(tag or "").strip()
    if s.startswith("{") and "}" in s:
        return s.rsplit("}", 1)[1]
    return s


def _elem_to_dict(elem: ET.Element) -> Any:
    """Convert XML ElementTree element to native dict representation."""
    d: Dict[str, Any] = {}
    if elem.attrib:
        d["@attributes"] = {_xml_local_name(k): v for k, v in elem.attrib.items()}

    children = list(elem)
    if children:
        child_dict: Dict[str, Any] = {}
        for child in children:
            child_val = _elem_to_dict(child)
            child_key = _xml_local_name(child.tag)
            if child_key in child_dict:
                if not isinstance(child_dict[child_key], list):
                    child_dict[child_key] = [child_dict[child_key]]
                child_dict[child_key].append(child_val)
            else:
                child_dict[child_key] = child_val
        d.update(child_dict)
    elif elem.text and elem.text.strip():
        text = elem.text.strip()
        if d:
            d["#text"] = _cast_primitive(text)
        else:
            return _cast_primitive(text)

    return d


def _safe_xml_tag(tag: Any) -> str:
    """Normalize arbitrary keys into valid XML element names."""
    clean = re.sub(r"[^A-Za-z0-9_.-]", "_", str(tag or "").strip())
    if not clean or clean[0].isdigit() or clean[0] in ".-" or clean.lower().startswith("xml"):
        return f"item_{clean or 'node'}"
    return clean


def _dict_to_elem(tag: str, d: Any) -> ET.Element:
    """Convert native dict representation to XML Element."""
    elem = ET.Element(_safe_xml_tag(tag))
    if isinstance(d, dict):
        for k, v in d.items():
            if k == "@attributes" and isinstance(v, dict):
                for attr_k, attr_v in v.items():
                    elem.set(_safe_xml_tag(attr_k), str(attr_v))
            elif k == "#text":
                elem.text = str(v)
            elif isinstance(v, list):
                for item in v:
                    elem.append(_dict_to_elem(k, item))
            else:
                elem.append(_dict_to_elem(k, v))
    else:
        elem.text = str(d) if d is not None else ""
    return elem


def execute_xml_yaml_json_converter(
    input_path: str,
    output_path: str,
    output_format: Optional[str] = None,
) -> Dict[str, Any]:
    """Perform bi-directional conversion across XML, YAML, and JSON files.

    Args:
        input_path: Source file path.
        output_path: Target destination path.
        output_format: Target format ('json', 'yaml', 'xml'). Auto-inferred if None.

    Returns:
        Structured result dictionary.
    """
    validate_safe_input_path(input_path, field_name="input_path")
    validate_safe_output_path(output_path, field_name="output_path")
    if output_format is not None and (not isinstance(output_format, str) or has_control_chars(output_format)):
        raise ValueError("Invalid output_format.")

    # Determine input format
    in_ext = os.path.splitext(input_path)[1].lower().lstrip(".")
    if in_ext in ("yml", "yaml"):
        input_fmt = "yaml"
    elif in_ext == "xml":
        input_fmt = "xml"
    else:
        input_fmt = "json"

    # Determine output format
    if not output_format:
        out_ext = os.path.splitext(output_path)[1].lower().lstrip(".")
        if out_ext in ("yml", "yaml"):
            output_format = "yaml"
        elif out_ext == "xml":
            output_format = "xml"
        else:
            output_format = "json"
    output_format = output_format.lower()
    if output_format not in ("json", "yaml", "xml"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    content = read_safe_input_text(input_path, field_name="input_path", encoding="utf-8-sig", errors="replace")

    # Parse input into Python object
    data: Any = None
    if input_fmt == "json":
        data = json.loads(content)
    elif input_fmt == "yaml":
        data = _parse_simple_yaml(content)
    elif input_fmt == "xml":
        root = _safe_parse_xml(content)
        data = {_xml_local_name(root.tag): _elem_to_dict(root)}

    # Serialize output
    serialized = ""
    if output_format == "json":
        serialized = json.dumps(data, indent=2, ensure_ascii=False)
    elif output_format == "yaml":
        serialized = _dump_simple_yaml(data)
    elif output_format == "xml":
        if isinstance(data, dict) and len(data) == 1:
            root_tag = list(data.keys())[0]
            root_elem = _dict_to_elem(root_tag, data[root_tag])
        else:
            root_elem = _dict_to_elem("root", data)
        ET.indent(root_elem, space="  ")
        serialized = ET.tostring(root_elem, encoding="unicode")
    atomic_write_text(output_path, serialized, encoding="utf-8")

    return {
        "status": "success",
        "input_format": input_fmt,
        "output_format": output_format,
        "input_path": sanitize_log_text(input_path),
        "output_path": sanitize_log_text(output_path),
        "record_type": type(data).__name__,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Bi-directional lossless data interchange converter for XML, YAML, and JSON."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to input file")
    parser.add_argument("--output", "-o", required=True, help="Path to output file")
    parser.add_argument(
        "--format",
        "-f",
        choices=["json", "yaml", "xml"],
        help="Target serialization format (inferred from file extension if omitted)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_xml_yaml_json_converter(
            input_path=args.input,
            output_path=args.output,
            output_format=args.format,
        )
        print(f"Successfully converted {res['input_format'].upper()} -> {res['output_format'].upper()}: {res['output_path']}")
        return 0
    except Exception as exc:
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
