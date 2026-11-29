"""Unit tests for all 10 data pipeline automation tools."""

import csv
import json
import os
import sys
import tempfile
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_pipeline_automation.tools.csv_excel_deduper_transformer import execute_csv_excel_deduper_transformer
from data_pipeline_automation.tools.json_schema_validator_repair import execute_json_schema_validator_repair
from data_pipeline_automation.tools.phone_email_normalizer import execute_phone_email_normalizer
from data_pipeline_automation.tools.sqlite_batch_loader import execute_sqlite_batch_loader
from data_pipeline_automation.tools.dataset_diff_engine import execute_dataset_diff_engine
from data_pipeline_automation.tools.xml_yaml_json_converter import execute_xml_yaml_json_converter
from data_pipeline_automation.tools.data_anonymizer_pseudonymizer import execute_data_anonymizer_pseudonymizer
from data_pipeline_automation.tools.columnar_stats_profiler import execute_columnar_stats_profiler
from data_pipeline_automation.tools.log_regex_slicer import execute_log_regex_slicer
from data_pipeline_automation.tools.text_encoding_normalizer import execute_text_encoding_normalizer


def test_tool_01_deduper(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("id,name,email\n1, Alice ,alice@test.com\n2,Bob,bob@test.com\n3,Alice,alice@test.com\n", encoding="utf-8")
    out_file = tmp_path / "cleaned.csv"

    res = execute_csv_excel_deduper_transformer(
        input_path=str(csv_file),
        output_path=str(out_file),
        dedupe_columns=["email"],
        trim_whitespace=True,
    )
    assert res["status"] == "success"
    assert res["initial_rows"] == 3
    assert res["final_rows"] == 2
    assert res["duplicates_removed"] == 1


def test_tool_01_deduper_case_insensitive(tmp_path):
    csv_file = tmp_path / "case.csv"
    csv_file.write_text("email\na@x.com\nA@X.com\n", encoding="utf-8")
    res = execute_csv_excel_deduper_transformer(
        input_path=str(csv_file),
        dedupe_columns=["email"],
    )
    assert res["final_rows"] == 1
    assert res["duplicates_removed"] == 1


def test_tool_02_json_repair(tmp_path):
    # Malformed JSON with trailing comma, single quotes, unquoted keys
    bad_json = "{ name: 'Test Server', port: 8080, }"
    in_file = tmp_path / "bad.json"
    in_file.write_text(bad_json, encoding="utf-8")
    out_file = tmp_path / "fixed.json"

    res = execute_json_schema_validator_repair(
        input_path=str(in_file),
        repair=True,
        output_path=str(out_file),
    )
    assert res["status"] == "success"
    assert res["valid"] is True
    assert res["repaired"] is True


def test_tool_03_phone_email_normalizer():
    res = execute_phone_email_normalizer(phone="(555) 234-5678", email="User.Name+Tag@Example.COM")
    assert res["status"] == "success"
    item = res["results"][0]
    assert item["email"]["normalized"] == "user.name+tag@example.com"
    assert item["email"]["valid"] is True
    assert item["phone"]["valid"] is True
    assert item["phone"]["normalized"].startswith("+1")


def test_tool_04_sqlite_loader(tmp_path):
    csv_file = tmp_path / "records.csv"
    csv_file.write_text("id,metric,score\n1,latency,42.5\n2,throughput,1200\n", encoding="utf-8")
    db_file = tmp_path / "test.db"

    res = execute_sqlite_batch_loader(
        db_path=str(db_file),
        table_name="metrics",
        input_path=str(csv_file),
    )
    assert res["status"] == "success"
    assert res["rows_inserted"] == 2
    assert os.path.isfile(str(db_file))


def test_tool_05_dataset_diff(tmp_path):
    file_a = tmp_path / "v1.csv"
    file_b = tmp_path / "v2.csv"
    file_a.write_text("id,val\n1,alpha\n2,beta\n", encoding="utf-8")
    file_b.write_text("id,val\n1,alpha\n2,gamma\n3,delta\n", encoding="utf-8")

    res = execute_dataset_diff_engine(
        file_a=str(file_a),
        file_b=str(file_b),
        key_column="id",
    )
    assert res["status"] == "success"
    assert res["added_rows_count"] == 1
    assert res["modified_rows_count"] == 1
    assert res["unchanged_rows_count"] == 1


def test_tool_06_converter(tmp_path):
    in_json = tmp_path / "data.json"
    in_json.write_text('{"service": "gateway", "port": 443}', encoding="utf-8")
    out_yaml = tmp_path / "data.yaml"

    res = execute_xml_yaml_json_converter(
        input_path=str(in_json),
        output_path=str(out_yaml),
        output_format="yaml",
    )
    assert res["status"] == "success"
    assert os.path.isfile(str(out_yaml))


def test_tool_07_anonymizer(tmp_path):
    csv_file = tmp_path / "pii.csv"
    csv_file.write_text("id,name,email\n101,John Doe,john@corp.com\n", encoding="utf-8")
    out_file = tmp_path / "sanitized.csv"

    res = execute_data_anonymizer_pseudonymizer(
        input_path=str(csv_file),
        fields=["name", "email"],
        method="mask",
        output_path=str(out_file),
    )
    assert res["status"] == "success"
    assert res["records_processed"] == 1
    content = out_file.read_text(encoding="utf-8")
    assert "john@corp.com" not in content


def test_tool_08_profiler(tmp_path):
    csv_file = tmp_path / "profile_test.csv"
    csv_file.write_text("id,category,price\n1,widget,10.5\n2,widget,20.0\n3,,30.0\n", encoding="utf-8")

    res = execute_columnar_stats_profiler(input_path=str(csv_file))
    assert res["status"] == "success"
    assert res["column_count"] == 3
    assert res["columns"]["category"]["null_count"] == 1


def test_tool_09_log_slicer(tmp_path):
    log_file = tmp_path / "access.log"
    log_line = '192.168.1.1 - admin [10/Nov/2026:10:00:00 +0000] "GET /api/v1/health HTTP/1.1" 200 450'
    log_file.write_text(log_line + "\n", encoding="utf-8")

    res = execute_log_regex_slicer(
        log_path=str(log_file),
        format_type="common",
    )
    assert res["status"] == "success"
    assert res["parsed_count"] == 1
    assert res["sample_records"][0]["status"] == "200"


def test_tool_10_encoding_normalizer(tmp_path):
    txt_file = tmp_path / "legacy.txt"
    # Write UTF-8 with BOM
    txt_file.write_bytes(b"\xef\xbb\xbfHello world\r\n")
    out_file = tmp_path / "clean.txt"

    res = execute_text_encoding_normalizer(
        input_path=str(txt_file),
        output_path=str(out_file),
        target_encoding="utf-8",
        normalize_newlines=True,
    )
    assert res["status"] == "success"
    assert res["detected_encoding"] == "utf-8-sig"
    assert out_file.read_bytes() == b"Hello world\n"
