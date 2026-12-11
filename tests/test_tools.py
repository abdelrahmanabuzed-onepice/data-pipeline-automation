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


def test_tool_02_schema_rejects_boolean_as_number(tmp_path):
    """Verify Python bool does not pass JSON Schema 'number' validation."""
    in_file = tmp_path / "bool_num.json"
    schema_file = tmp_path / "schema.json"
    in_file.write_text('{"score": true}', encoding="utf-8")
    schema_file.write_text('{"type": "object", "properties": {"score": {"type": "number"}}}', encoding="utf-8")

    res = execute_json_schema_validator_repair(input_path=str(in_file), schema_path=str(schema_file), repair=False)
    assert res["valid"] is False
    assert any("boolean" in err for err in res["validation_errors"])


def test_tool_07_anonymizer_preserves_json_none(tmp_path):
    """Verify None fields in JSON stay None rather than getting hashed as literal 'None'."""
    in_json = tmp_path / "null_email.json"
    out_json = tmp_path / "sanitized.json"
    in_json.write_text('[{"name": "Alice", "email": null}]', encoding="utf-8")

    execute_data_anonymizer_pseudonymizer(
        input_path=str(in_json), fields=["email"], method="hash", output_path=str(out_json)
    )
    loaded = json.loads(out_json.read_text(encoding="utf-8"))
    assert loaded[0]["email"] is None


def test_tool_04_sqlite_loader_digit_identifiers(tmp_path):
    """Verify digit-leading table and column names are safely sanitized for SQLite."""
    csv_file = tmp_path / "digit_cols.csv"
    csv_file.write_text("1st_col,val\n10,ok\n", encoding="utf-8")
    db_file = tmp_path / "digit.db"

    res = execute_sqlite_batch_loader(db_path=str(db_file), table_name="123_metrics", input_path=str(csv_file))
    assert res["status"] == "success"
    assert res["rows_inserted"] == 1
    assert not res["table"][0].isdigit()


def test_xml_converter_rejects_doctype_xxe(tmp_path):
    """Verify XXE/DTD declarations are blocked before XML parsing."""
    import pytest
    bad_xml = tmp_path / "xxe.xml"
    bad_xml.write_text(
        '<?xml version="1.0"?><!DOCTYPE root [<!ENTITY ex SYSTEM "file:///etc/passwd">]><root>&ex;</root>',
        encoding="utf-8",
    )
    out_json = tmp_path / "xxe.json"
    with pytest.raises(ValueError, match="DTD/ENTITY"):
        execute_xml_yaml_json_converter(input_path=str(bad_xml), output_path=str(out_json), output_format="json")


def test_csv_deduper_bom_semicolon_and_formula_neutralization(tmp_path):
    """Verify UTF-8-SIG BOM stripping, semicolon delimiter support, and formula neutralization."""
    src_csv = tmp_path / "arabic_semicolon.csv"
    src_csv.write_bytes(
        (
            "email;name;note\n"
            "lead@company.test;أحمد;=cmd|'/C calc'!A0\n"
            "LEAD@COMPANY.TEST;Ahmed Duplicate;ok\n"
        ).encode("utf-8-sig")
    )
    out_csv = tmp_path / "safe_out.csv"

    res = execute_csv_excel_deduper_transformer(
        input_path=str(src_csv),
        output_path=str(out_csv),
        dedupe_columns=["email"],
        excel_bom=True,
    )
    assert res["delimiter_detected"] == ";"
    assert res["columns"][0] == "email"
    assert res["final_rows"] == 1
    raw = out_csv.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "'=cmd|'/C calc'!A0" in text


def test_log_slicer_redacts_public_ip_and_url_credentials_while_preserving_lan(tmp_path):
    """Verify public IPv4 & embedded credentials are scrubbed in logs while RFC1918 stays visible."""
    log_file = tmp_path / "mixed.log"
    log_file.write_text(
        '203.0.113.20 - admin [10/Nov/2026:10:00:00 +0000] "GET https://user:pw123@example.com/p HTTP/1.1" 200 120\n'
        '10.0.0.5 - svc [10/Nov/2026:10:01:00 +0000] "GET /health HTTP/1.1" 200 15\n',
        encoding="utf-8",
    )
    out_json = tmp_path / "sliced.json"
    res = execute_log_regex_slicer(log_path=str(log_file), format_type="common", output_path=str(out_json))
    assert res["parsed_count"] == 2
    records = json.loads(out_json.read_text(encoding="utf-8"))
    assert records[0]["client_ip"] == "[REDACTED-IP]"
    assert "[REDACTED-SECRET]" in records[0]["path"]
    assert "pw123" not in records[0]["path"]
    assert records[1]["client_ip"] == "10.0.0.5"


def test_privacy_ipv6_db_uri_tokens_and_csv_formula_hygiene():
    from data_pipeline_automation.tools._privacy import (
        csv_safe_cell,
        is_local_ip,
        is_public_ip,
        sanitize_log_text,
    )

    assert is_local_ip("::1") is True
    assert is_local_ip("::ffff:127.0.0.1") is True
    assert is_public_ip("2001:db8::4") is True
    assert is_public_ip("::ffff:203.0.113.8") is True
    assert is_public_ip("10:12:45") is False

    raw = (
        "10:12:45 db=postgresql://admin:PgPass!@203.0.113.10:5432/prod "
        "v6=2001:db8::4 mapped=::ffff:198.51.100.7 local=127.0.0.1/::1 "
        r"auth='Authorization: Bearer github_pat_1234567890abcdef' path=C:\Users\sampleuser\d C:\Users\Public\ok"
    )
    once = sanitize_log_text(raw)
    assert once == sanitize_log_text(once)
    assert "10:12:45" in once
    assert "PgPass!" not in once
    assert "203.0.113.10" not in once
    assert "2001:db8::4" not in once
    assert "198.51.100.7" not in once
    assert "github_pat_1234567890abcdef" not in once
    assert "C:\\Users\\[REDACTED-USER]" in once
    assert "C:\\Users\\Public\\ok" in once
    assert "127.0.0.1" in once
    assert csv_safe_cell(" =CMD|calc\r\nnext") == "' =CMD|calc\nnext"


def test_sqlite_loader_preserves_egyptian_phone_leading_zeros_and_bom(tmp_path):
    import sqlite3

    csv_file = tmp_path / "contacts.csv"
    csv_file.write_bytes("name,phone,amount\nأحمد,01012345678,42\n".encode("utf-8-sig"))
    db_file = tmp_path / "contacts.db"

    res = execute_sqlite_batch_loader(db_path=str(db_file), table_name="leads", input_path=str(csv_file))
    assert res["columns"] == ["name", "phone", "amount"]
    assert res["rows_inserted"] == 1

    conn = sqlite3.connect(str(db_file))
    try:
        row = conn.execute("SELECT name, phone, amount FROM leads").fetchone()
    finally:
        conn.close()
    assert row == ("أحمد", "01012345678", 42)


def test_anonymizer_hmac_csv_formula_bom_and_schema_enum_bounds(tmp_path):
    src_csv = tmp_path / "pii.csv"
    src_csv.write_bytes("email,note\na@b.test,=cmd|calc\n".encode("utf-8-sig"))
    out_csv = tmp_path / "pii_safe.csv"

    res = execute_data_anonymizer_pseudonymizer(
        input_path=str(src_csv),
        fields=["email"],
        salt="strong_key",
        method="hmac",
        output_path=str(out_csv),
        excel_bom=True,
    )
    assert res["method"] == "hmac"
    raw = out_csv.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "a@b.test" not in text
    assert "'=cmd|calc" in text

    data_file = tmp_path / "item.json"
    schema_file = tmp_path / "item_schema.json"
    data_file.write_text('{"role": "guest", "count": 999, "extra": 1}', encoding="utf-8")
    schema_file.write_text(
        json.dumps({
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "role": {"type": "string", "enum": ["admin", "user"]},
                "count": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        }),
        encoding="utf-8",
    )
    val_res = execute_json_schema_validator_repair(input_path=str(data_file), schema_path=str(schema_file), repair=False)
    assert val_res["valid"] is False
    joined = " | ".join(val_res["validation_errors"])
    assert "enum" in joined
    assert "maximum" in joined
    assert "Unexpected additional property" in joined


def test_mena_arabic_phone_e164_batch_formula_bom_and_unicode_converter(tmp_path):
    """Verify Egyptian/Gulf/Arabic-numeral E.164 normalization, CSV safety/BOM, schema patterns, and Arabic XML/JSON."""
    import pytest
    from data_pipeline_automation.tools._privacy import sanitize_log_text
    from data_pipeline_automation.tools.phone_email_normalizer import (
        normalize_phone,
    )

    assert normalize_phone("01012345678", default_country="EG")["normalized"] == "+201012345678"
    assert normalize_phone("٠١٠١٢٣٤٥٦٧٨", default_country="EG")["normalized"] == "+201012345678"
    assert normalize_phone("00201012345678", default_country="EG")["normalized"] == "+201012345678"
    assert normalize_phone("201012345678", default_country="EG")["normalized"] == "+201012345678"
    assert normalize_phone("0551234567", default_country="SA")["normalized"] == "+966551234567"
    assert normalize_phone("0501234567", default_country="AE")["normalized"] == "+971501234567"

    in_csv = tmp_path / "leads_ar.csv"
    in_csv.write_bytes(
        (
            "name,phone,email,note\n"
            "أحمد,01012345678,AHMED@ACME.TEST,=cmd|calc Proxy-Authorization: Basic secret12345 C:/Users/abdelrahman/f.txt\n"
        ).encode("utf-8-sig")
    )
    out_csv = tmp_path / "leads_norm.csv"
    batch_res = execute_phone_email_normalizer(
        input_path=str(in_csv),
        output_path=str(out_csv),
        default_country="EG",
        excel_bom=True,
    )
    assert batch_res["rows_processed"] == 1
    assert "abdelrahman" not in (batch_res["output_path"] or "")
    raw_bytes = out_csv.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    csv_text = raw_bytes.decode("utf-8-sig")
    assert "+201012345678" in csv_text
    assert "ahmed@acme.test" in csv_text
    assert "'=cmd|calc" in csv_text
    assert "secret12345" not in csv_text
    assert "abdelrahman" not in csv_text

    # Test schema pattern & minItems/maxItems
    p_data = tmp_path / "pattern_data.json"
    p_schema = tmp_path / "pattern_schema.json"
    p_data.write_text('{"phone": "invalid", "tags": ["a"]}', encoding="utf-8")
    p_schema.write_text(
        json.dumps({
            "type": "object",
            "properties": {
                "phone": {"type": "string", "pattern": r"^\+\d{8,15}$"},
                "tags": {"type": "array", "minItems": 2},
            },
        }),
        encoding="utf-8",
    )
    p_val = execute_json_schema_validator_repair(input_path=str(p_data), schema_path=str(p_schema), repair=False)
    assert p_val["valid"] is False
    assert any("pattern" in e for e in p_val["validation_errors"])
    assert any("minItems" in e for e in p_val["validation_errors"])

    # Test Arabic XML -> JSON / YAML preserves UTF-8 instead of \\uXXXX escapes + unknown format error
    ar_xml = tmp_path / "ar.xml"
    ar_xml.write_text("<lead><name>عبدالرحمن</name></lead>", encoding="utf-8")
    ar_json = tmp_path / "ar.json"
    execute_xml_yaml_json_converter(input_path=str(ar_xml), output_path=str(ar_json), output_format="json")
    assert "عبدالرحمن" in ar_json.read_text(encoding="utf-8")
    ar_yaml = tmp_path / "ar.yaml"
    execute_xml_yaml_json_converter(input_path=str(ar_xml), output_path=str(ar_yaml), output_format="yaml")
    assert "عبدالرحمن" in ar_yaml.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported output_format"):
        execute_xml_yaml_json_converter(input_path=str(ar_xml), output_path=str(tmp_path / "x.txt"), output_format="csv")

    assert sanitize_log_text(
        sanitize_log_text("C:/Users/abdelrahman/x Basic docs Proxy-Authorization: Basic abcdef12345")
    ) == "C:/Users/[REDACTED-USER]/x Basic docs Proxy-Authorization: Basic [REDACTED-SECRET]"


def test_privacy_kv_prose_json_schema_formats_and_sqlite_duplicate_columns(tmp_path):
    from data_pipeline_automation.tools._privacy import sanitize_log_text

    sample = (
        'Authorization: rawtok444 X-Goog-Api-Key: goog_9988 '
        'password="qSec!" "client_secret": "sec_12345" ghs_serviceToken1234 '
        'Basic docs explain Token bucket and Password failed prose'
    )
    once = sanitize_log_text(sample)
    assert once == sanitize_log_text(once)
    assert "Authorization: [REDACTED-SECRET]" in once
    assert "rawtok444" not in once
    assert "goog_9988" not in once
    assert 'password="[REDACTED-SECRET]"' in once
    assert "qSec!" not in once
    assert '"client_secret": "[REDACTED-SECRET]"' in once
    assert "sec_12345" not in once
    assert "ghs_serviceToken1234" not in once
    assert "Basic docs explain Token bucket and Password failed prose" in once

    # JSON schema format + uniqueItems validation
    s_data = tmp_path / "fmt.json"
    s_schema = tmp_path / "fmt_schema.json"
    s_data.write_text('{"email": "bad-mail", "ip": "999.1.1.1", "ids": ["a", "a"]}', encoding="utf-8")
    s_schema.write_text(
        json.dumps({
            "type": "object",
            "properties": {
                "email": {"type": "string", "format": "email"},
                "ip": {"type": "string", "format": "ipv4"},
                "ids": {"type": "array", "uniqueItems": True},
            },
        }),
        encoding="utf-8",
    )
    val = execute_json_schema_validator_repair(input_path=str(s_data), schema_path=str(s_schema), repair=False)
    assert val["valid"] is False
    joined_errs = " | ".join(val["validation_errors"])
    assert "email format" in joined_errs
    assert "ipv4 format" in joined_errs
    assert "uniqueItems" in joined_errs

    # SQLite loader handles colliding sanitized headers ("user_id", "user_id!") without crashing
    dup_csv = tmp_path / "dup_cols.csv"
    dup_csv.write_text("user_id,user_id!,note\n1,2,ok\n", encoding="utf-8")
    dup_db = tmp_path / "dup.sqlite"
    loaded = execute_sqlite_batch_loader(db_path=str(dup_db), table_name="items", input_path=str(dup_csv))
    assert loaded["columns"] == ["user_id", "user_id_2", "note"]
    assert loaded["rows_inserted"] == 1


def test_privacy_linux_home_unspecified_json_repair_urls_xml_tag_sanitization_and_csv_paths(tmp_path):
    import pytest
    from data_pipeline_automation.tools._privacy import is_local_ip, is_public_ip, sanitize_log_text

    assert is_local_ip("0.0.0.0") is True
    assert is_local_ip("::") is True
    assert is_public_ip("0.0.0.0") is False
    assert is_public_ip("::") is False

    cleaned = sanitize_log_text(
        "bind=http://0.0.0.0:8080/ok path=/home/abdelrahman/pipe.csv "
        "refresh_token=rt_8899 secret_key=sk_1122 sk-proj-short123456 AIza1234567890abcdef 203.0.113.5"
    )
    assert cleaned == sanitize_log_text(cleaned)
    assert "http://0.0.0.0:8080/ok" in cleaned
    assert "/home/[REDACTED-USER]/pipe.csv" in cleaned
    assert "abdelrahman" not in cleaned
    assert "203.0.113.5" not in cleaned
    for leaked in ("rt_8899", "sk_1122", "sk-proj-short123456", "AIza1234567890abcdef"):
        assert leaked not in cleaned

    # String-aware JSON repair preserves URLs with '//' and '/* ... */' globs inside quotes
    malformed = tmp_path / "url_jsonc.json"
    malformed.write_text(
        '{\n'
        '  // header comment\n'
        '  url: "https://example.com/v1//items",\n'
        '  glob: \'keep /* intact */\',\n'
        '  nested: { count: 2, },\n'
        '}\n',
        encoding="utf-8",
    )
    repaired_out = tmp_path / "repaired.json"
    rep_res = execute_json_schema_validator_repair(input_path=str(malformed), repair=True, output_path=str(repaired_out))
    assert rep_res["valid"] is True
    assert rep_res["repaired"] is True
    rep_data = json.loads(repaired_out.read_text(encoding="utf-8"))
    assert rep_data["url"] == "https://example.com/v1//items"
    assert rep_data["glob"] == "keep /* intact */"
    assert rep_data["nested"]["count"] == 2

    # JSON -> XML sanitizes tag names containing spaces/punctuation cleanly
    src_json = tmp_path / "spaced_keys.json"
    src_json.write_text(json.dumps({"lead info": {"full name": "عبدالرحمن", "1st_code": "A1"}}, ensure_ascii=False), encoding="utf-8")
    out_xml = tmp_path / "spaced_keys.xml"
    conv_res = execute_xml_yaml_json_converter(input_path=str(src_json), output_path=str(out_xml), output_format="xml")
    assert conv_res["status"] == "success"
    xml_body = out_xml.read_text(encoding="utf-8")
    assert "<lead_info>" in xml_body
    assert "<full_name>عبدالرحمن</full_name>" in xml_body
    assert "<item_1st_code>A1</item_1st_code>" in xml_body

    # CSV deduper sanitizes missing profile path in FileNotFoundError
    with pytest.raises(FileNotFoundError, match=r"\[REDACTED-USER\]"):
        execute_csv_excel_deduper_transformer(input_path="C:/Users/abdelrahman/missing_leads.csv")


def test_cycle_242_privacy_cp1256_arabic_bom_schema_sqlite_e164_and_cli_sanitization(tmp_path, capsys):
    import sqlite3
    import pytest
    from data_pipeline_automation.tools._privacy import sanitize_log_text, csv_safe_cell
    from data_pipeline_automation.tools import text_encoding_normalizer as enc_mod
    from data_pipeline_automation.tools import json_schema_validator_repair as js_mod
    from data_pipeline_automation.tools import columnar_stats_profiler as prof_mod
    from data_pipeline_automation.tools import dataset_diff_engine as diff_mod
    from data_pipeline_automation.tools import log_regex_slicer as log_mod

    # 1. Privacy regex edge cases: dotted IP filename suffix, --private-key, bracket stop, malformed URL port, Windows/Linux semicolon bounds
    raw_msg = (
        "host_203.0.113.5.log 1.2.3.4.5 --private-key topsec123 [secret=val456] "
        "http://203.0.113.5:99999/api /home/abdelrahman/x;next C:\\Users\\abdelrahman\\y;z"
    )
    cleaned = sanitize_log_text(raw_msg)
    assert cleaned == sanitize_log_text(cleaned)
    assert "203.0.113.5" not in cleaned
    assert "1.2.3.4.5" in cleaned
    assert "topsec123" not in cleaned
    assert "val456" not in cleaned
    assert "[secret=[REDACTED-SECRET]]" in cleaned
    assert "/home/[REDACTED-USER]/x;next" in cleaned
    assert "abdelrahman" not in cleaned
    assert csv_safe_cell("\n=cmd|'/C calc'!A0") == "'\n=cmd|'/C calc'!A0"

    # 2. Windows-1256 Arabic detection must beat Windows-1252/ISO-8859-1 mojibake
    arabic_cp1256 = tmp_path / "arabic_cp1256.txt"
    arabic_text = "مرحبا عبدالرحمن بيانات القاهرة\r\n"
    arabic_cp1256.write_bytes(arabic_text.encode("windows-1256"))
    utf8_out = tmp_path / "arabic_utf8.txt"
    enc_res = execute_text_encoding_normalizer(input_path=str(arabic_cp1256), output_path=str(utf8_out))
    assert enc_res["detected_encoding"] == "windows-1256"
    assert utf8_out.read_text(encoding="utf-8") == "مرحبا عبدالرحمن بيانات القاهرة\n"

    # French/Latin Windows-1252 continues to detect as windows-1252
    french_cp1252 = tmp_path / "french_cp1252.txt"
    french_cp1252.write_bytes("Café naïve résumé\n".encode("windows-1252"))
    fr_res = execute_text_encoding_normalizer(input_path=str(french_cp1252))
    assert fr_res["detected_encoding"] == "windows-1252"

    # 3. JSON validator supports UTF-8 BOM and refuses missing schema_path instead of false-passing
    bom_json = tmp_path / "bom.json"
    bom_json.write_bytes(json.dumps({"name": "عبدالرحمن"}, ensure_ascii=False).encode("utf-8-sig"))
    bom_schema = tmp_path / "schema_bom.json"
    bom_schema.write_bytes(json.dumps({"type": "object", "required": ["name"]}).encode("utf-8-sig"))
    ok_res = execute_json_schema_validator_repair(input_path=str(bom_json), schema_path=str(bom_schema), repair=False)
    assert ok_res["valid"] is True
    with pytest.raises(FileNotFoundError, match=r"\[REDACTED-USER\]"):
        execute_json_schema_validator_repair(input_path=str(bom_json), schema_path="C:/Users/abdelrahman/missing_schema.json")

    # 4. SQLite batch loader preserves E.164 '+' phone numbers as TEXT instead of coercing via int()
    phones_csv = tmp_path / "leads.csv"
    phones_csv.write_text("name,phone\nAli,+201001234567\nOmar,01098765432\n", encoding="utf-8-sig")
    db_file = tmp_path / "leads.sqlite"
    load_res = execute_sqlite_batch_loader(db_path=str(db_file), table_name="leads", input_path=str(phones_csv))
    assert load_res["status"] == "success"
    with sqlite3.connect(str(db_file)) as conn:
        rows = conn.execute('SELECT phone FROM "leads" ORDER BY rowid').fetchall()
    assert rows == [("+201001234567",), ("01098765432",)]

    # 5. Columnar stats profiler handles BOM header, Arabic strings, and 'nan'/'inf' strings safely
    stats_csv = tmp_path / "stats.csv"
    stats_csv.write_bytes("الاسم,metric\nسارة,nan\nعلي,42\n".encode("utf-8-sig"))
    stats_out = tmp_path / "stats.json"
    prof_res = prof_mod.execute_columnar_stats_profiler(input_path=str(stats_csv), output_path=str(stats_out))
    assert "الاسم" in prof_res["columns"]
    assert prof_res["columns"]["metric"]["type"] == "string"
    assert "سارة" in stats_out.read_text(encoding="utf-8")

    # 6. XML converter sanitizes @attributes keys
    attr_json = tmp_path / "attrs.json"
    attr_json.write_text(json.dumps({"record": {"@attributes": {"lead id": "77"}, "#text": "ok"}}), encoding="utf-8")
    attr_xml = tmp_path / "attrs.xml"
    execute_xml_yaml_json_converter(input_path=str(attr_json), output_path=str(attr_xml), output_format="xml")
    assert 'lead_id="77"' in attr_xml.read_text(encoding="utf-8")

    # 7. CLI stderr sanitization across tools
    for mod, args in (
        (enc_mod, ["--input", "C:/Users/abdelrahman/203.0.113.5/missing.txt"]),
        (js_mod, ["--input", "C:/Users/abdelrahman/203.0.113.5/missing.json"]),
        (prof_mod, ["--input", "C:/Users/abdelrahman/203.0.113.5/missing.csv"]),
        (diff_mod, ["--file-a", "C:/Users/abdelrahman/203.0.113.5/a.csv", "--file-b", "b.csv"]),
        (log_mod, ["--log-path", "C:/Users/abdelrahman/203.0.113.5/app.log"]),
    ):
        assert mod.main(args) == 1
        err = capsys.readouterr().err
        assert "abdelrahman" not in err and "203.0.113.5" not in err
        assert "[REDACTED-USER]" in err and "[REDACTED-IP]" in err


def test_cycle_264_privacy_json_short_sg_sqlite_nan_yaml_schema_and_rtl_bidi_phones(tmp_path):
    """Verify Cycle #264 JSON privacy boundaries, SQLite/YAML nan-as-text preservation, schema finiteness, and RTL bidi phone/email cleaning."""
    import sqlite3
    import pytest
    from data_pipeline_automation.tools._privacy import sanitize_log_text
    from data_pipeline_automation.tools.phone_email_normalizer import normalize_email, normalize_phone

    # 1. Privacy brace/quote idempotency + 12-char AQ. + short dotted/single SG. tokens
    raw_json = (
        '{"Authorization": "Bearer secret_tok_99", "aq": "AQ.Abcdef123456", '
        '"sg": "SG.PrefixToken123456.s4", "win": "C:\\Users\\abdelrahman", "nix": "/home/abdelrahman"}'
    )
    cleaned = sanitize_log_text(raw_json)
    assert cleaned == sanitize_log_text(cleaned)
    for leak in ("secret_tok_99", "AQ.Abcdef123456", "PrefixToken123456", ".s4", "abdelrahman"):
        assert leak not in cleaned
    assert '"Bearer [REDACTED-SECRET]"' in cleaned
    assert '"/home/[REDACTED-USER]"' in cleaned

    # 2. SQLite batch loader rejects bool batch_size & preserves literal "nan"/"inf" as TEXT (not NULL)
    with pytest.raises(ValueError, match="batch_size"):
        execute_sqlite_batch_loader(db_path=":memory:", table_name="t", input_path="nonexistent.csv", batch_size=True)  # type: ignore[arg-type]

    nan_csv = tmp_path / "metrics.csv"
    nan_csv.write_text("label,val\na,nan\nb,inf\n", encoding="utf-8")
    nan_db = tmp_path / "metrics.sqlite"
    execute_sqlite_batch_loader(db_path=str(nan_db), table_name="metrics", input_path=str(nan_csv))
    with sqlite3.connect(str(nan_db)) as conn:
        rows = conn.execute('SELECT val FROM "metrics" ORDER BY rowid').fetchall()
    assert rows == [("nan",), ("inf",)]

    # 3. YAML -> JSON converter preserves "nan"/"inf" as strings instead of invalid JSON NaN/Infinity
    yml_in = tmp_path / "vals.yaml"
    yml_in.write_text("code: nan\nlimit: inf\n", encoding="utf-8")
    json_out = tmp_path / "vals.json"
    execute_xml_yaml_json_converter(input_path=str(yml_in), output_path=str(json_out), output_format="json")
    assert json.loads(json_out.read_text(encoding="utf-8")) == {"code": "nan", "limit": "inf"}

    # 4. Schema validator rejects bool indent and non-finite NaN floats
    sc_path = tmp_path / "num_schema.json"
    sc_path.write_text(json.dumps({"type": "object", "properties": {"score": {"type": "number"}}}), encoding="utf-8")
    data_nan = tmp_path / "nan.json"
    data_nan.write_text('{"score": NaN}', encoding="utf-8")
    res_nan = execute_json_schema_validator_repair(input_path=str(data_nan), schema_path=str(sc_path), repair=False)
    assert res_nan["valid"] is False and any("Non-finite" in e for e in res_nan["validation_errors"])
    with pytest.raises(ValueError, match="indent"):
        execute_json_schema_validator_repair(input_path=str(sc_path), indent=True)  # type: ignore[arg-type]

    # 5. WhatsApp/Excel RTL bidi + BOM + Eastern Arabic digits normalize cleanly to +201001234567 & lowercase email
    ph = normalize_phone("\u202a+٢٠ ١٠٠ ١٢٣ ٤٥٦٧\u202c", default_country="EG")
    assert ph["valid"] is True and ph["normalized"] == "+201001234567"
    em = normalize_email("\u200fUser.Name@Example.COM\ufeff")
    assert em["valid"] is True and em["normalized"] == "user.name@example.com"


def test_cycle_291_privacy_parens_enum_bool_anonymizer_guards_and_bom_log(tmp_path):
    """Verify Cycle #291 parens/SG. privacy, JSON enum bool/int separation, anonymizer guards/.JSON, BOM logs, and deduper case check."""
    import json
    import pytest
    from data_pipeline_automation.tools import (
        csv_excel_deduper_transformer as dedupe_mod,
        data_anonymizer_pseudonymizer as anon_mod,
        log_regex_slicer as log_mod,
    )
    from data_pipeline_automation.tools._privacy import sanitize_log_text

    # 1. Parenthesized DB URIs, secrets, user paths & 8-char SendGrid keys preserve delimiters
    raw = (
        r"(postgres://u:dbpass@203.0.113.5/app) (password=pass_99) "
        r"(/home/alice) (C:\Users\alice) sg=SG.abc12345.xyz1234567"
    )
    masked = sanitize_log_text(raw)
    assert sanitize_log_text(masked) == masked
    for leak in ("dbpass", "203.0.113.5", "pass_99", "alice", "abc12345", "xyz1234567"):
        assert leak not in masked
    assert "(postgres://[REDACTED-SECRET]@[REDACTED-IP]/app)" in masked
    assert "(password=[REDACTED-SECRET])" in masked
    assert "(/home/[REDACTED-USER])" in masked
    assert "(C:\\Users\\[REDACTED-USER])" in masked
    assert "sg=[REDACTED-SECRET]" in masked

    # 2. JSON Schema enum rejects True in [1, 2] and 1 in [True], and enforces additionalProperties=False cleanly
    bool_data = tmp_path / "bool_enum.json"
    bool_data.write_text('{"flag": true, "num": 1}', encoding="utf-8")
    enum_schema = tmp_path / "enum_schema.json"
    enum_schema.write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {"flag": {"enum": [1, 2]}, "num": {"enum": [True]}},
            }
        ),
        encoding="utf-8",
    )
    res_enum = execute_json_schema_validator_repair(input_path=str(bool_data), schema_path=str(enum_schema), repair=False)
    assert res_enum["valid"] is False
    assert len(res_enum["validation_errors"]) == 2

    strict_obj = tmp_path / "extra.json"
    strict_obj.write_text('{"unexpected": 1}', encoding="utf-8")
    strict_schema = tmp_path / "strict_empty.json"
    strict_schema.write_text(json.dumps({"type": "object", "additionalProperties": False}), encoding="utf-8")
    res_strict = execute_json_schema_validator_repair(input_path=str(strict_obj), schema_path=str(strict_schema), repair=False)
    assert res_strict["valid"] is False and any("additional property" in e for e in res_strict["validation_errors"])

    # 3. Data anonymizer rejects unknown method & handles uppercase .JSON files properly
    upper_json = tmp_path / "USERS.JSON"
    upper_json.write_text(json.dumps([{"email": "secret@example.com"}]), encoding="utf-8")
    out_upper = tmp_path / "ANON.JSON"
    anon_res = anon_mod.execute_data_anonymizer_pseudonymizer(
        input_path=str(upper_json),
        fields=["email"],
        method="hmac",
        output_path=str(out_upper),
    )
    assert anon_res["records_processed"] == 1
    assert "secret@example.com" not in out_upper.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported anonymization method"):
        anon_mod.execute_data_anonymizer_pseudonymizer(input_path=str(upper_json), fields=["email"], method="plaintext")

    # 4. Log regex slicer validates max_lines & strips UTF-8 BOM on first syslog line
    bom_log = tmp_path / "sys_bom.log"
    bom_log.write_bytes("\ufeffOct 11 22:14:15 srv sshd[2304]: ok\n".encode("utf-8"))
    log_res = log_mod.execute_log_regex_slicer(log_path=str(bom_log), format_type="syslog")
    assert log_res["parsed_count"] == 1
    for bad_max in (0, True):
        with pytest.raises(ValueError, match="max_lines"):
            log_mod.execute_log_regex_slicer(log_path=str(bom_log), max_lines=bad_max)  # type: ignore[arg-type]

    # 5. CSV deduper rejects invalid case_transform cleanly
    csv_in = tmp_path / "sample.csv"
    csv_in.write_text("email\na@example.com\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported case_transform"):
        dedupe_mod.execute_csv_excel_deduper_transformer(input_path=str(csv_in), case_transform="invalid_case")


def test_cycle308_privacy_0_8_json_escaped_apos_xml_yaml_bom_sqlite_nested_json_and_symlink_guards(tmp_path, monkeypatch):
    import json
    import sqlite3
    import pytest
    from data_pipeline_automation.tools import csv_excel_deduper_transformer as dedupe_mod
    from data_pipeline_automation.tools._privacy import sanitize_log_text
    from data_pipeline_automation.tools.json_schema_validator_repair import (
        _repair_json_string,
        execute_json_schema_validator_repair,
    )
    from data_pipeline_automation.tools.sqlite_batch_loader import execute_sqlite_batch_loader
    from data_pipeline_automation.tools.xml_yaml_json_converter import (
        _parse_simple_yaml,
        _safe_parse_xml,
    )

    assert "local=0.1.2.3" in sanitize_log_text("local=0.1.2.3")

    repaired = _repair_json_string("{'msg': 'it\\'s working', tail: 1,}")
    assert json.loads(repaired) == {"msg": "it's working", "tail": 1}

    schema_file = tmp_path / "bool_len.json"
    schema_file.write_text(json.dumps({"type": "object", "properties": {"name": {"type": "string", "minLength": True}}}), encoding="utf-8")
    data_file = tmp_path / "bool_len_data.json"
    data_file.write_text(json.dumps({"name": ""}), encoding="utf-8")
    res_len = execute_json_schema_validator_repair(input_path=str(data_file), schema_path=str(schema_file), repair=False)
    assert res_len["valid"] is True

    root = _safe_parse_xml("\ufeff<root><ok>1</ok></root>")
    assert root.findtext("ok") == "1"
    with pytest.raises(ValueError, match="NUL"):
        _safe_parse_xml("<root>\x00</root>")
    with pytest.raises(ValueError, match="XXE"):
        _safe_parse_xml("<!ELEMENT root ANY><root/>")
    parsed_yaml = _parse_simple_yaml("\ufeffservice: web\nport: 8080")
    assert parsed_yaml["service"] == "web"

    nested_json = tmp_path / "nested.json"
    nested_json.write_text(json.dumps([{"name": "app", "tags": ["a", "b"], "meta": {"env": "prod"}}]), encoding="utf-8")
    db_file = tmp_path / "nested.db"
    db_res = execute_sqlite_batch_loader(str(db_file), "apps", str(nested_json))
    assert db_res["rows_inserted"] == 1
    with sqlite3.connect(str(db_file)) as conn:
        row = conn.execute("SELECT name, tags, meta FROM apps").fetchone()
    assert row[0] == "app"
    assert json.loads(row[1]) == ["a", "b"]
    assert json.loads(row[2]) == {"env": "prod"}

    mixed_json = tmp_path / "mixed.json"
    mixed_json.write_text(json.dumps([{"a": 1}, "bad_elem"]), encoding="utf-8")
    with pytest.raises(ValueError, match="all be JSON objects"):
        execute_sqlite_batch_loader(str(db_file), "apps2", str(mixed_json))

    sample_csv = tmp_path / "sample_dedupe.csv"
    sample_csv.write_text("k\nv\n", encoding="utf-8")
    sym_out = tmp_path / "sym_out.csv"
    monkeypatch.setattr(dedupe_mod.os.path, "islink", lambda p: str(p) == str(sym_out))
    with pytest.raises(ValueError, match="symlink/reparse"):
        dedupe_mod.execute_csv_excel_deduper_transformer(input_path=str(sample_csv), output_path=str(sym_out))


def test_cycle336_reparse_tag_precision_size_cap_atomic_fsync_schema_bool_bounds_and_pipeline_guards(
    tmp_path, monkeypatch, capsys
):
    import types
    import pytest
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.sqlite_batch_loader import execute_sqlite_batch_loader
    from data_pipeline_automation.tools.data_anonymizer_pseudonymizer import execute_data_anonymizer_pseudonymizer
    from data_pipeline_automation.tools.json_schema_validator_repair import (
        _validate_against_schema,
        execute_json_schema_validator_repair,
    )
    from data_pipeline_automation.tools.xml_yaml_json_converter import execute_xml_yaml_json_converter
    from data_pipeline_automation.tools.log_regex_slicer import execute_log_regex_slicer
    from data_pipeline_automation.tools.text_encoding_normalizer import execute_text_encoding_normalizer
    from data_pipeline_automation.tools.columnar_stats_profiler import execute_columnar_stats_profiler
    from data_pipeline_automation.tools.dataset_diff_engine import execute_dataset_diff_engine
    from data_pipeline_automation.tools.phone_email_normalizer import (
        execute_phone_email_normalizer,
        main as phone_email_main,
    )

    # 1. Extended _CLI_SECRET_RE + token prefix + idempotent [REDACTED-IP] URLs + non-str IP
    raw_secret_log = (
        "x_auth_token=tok123 db_password='secret456' --proxy-pass=pxPass9 "
        "smtp_pass: mailSec7 AQ.AbCdEf1234567890"
    )
    scrubbed_secret = _privacy.sanitize_log_text(raw_secret_log)
    for leak in ("tok123", "secret456", "pxPass9", "mailSec7", "AQ.AbCdEf1234567890"):
        assert leak not in scrubbed_secret
    assert _privacy.sanitize_log_text(scrubbed_secret) == scrubbed_secret

    redacted_url = "https://alice:hunter2@[REDACTED-IP]:8080/v1?ok=1"
    once_url = _privacy.sanitize_log_text(redacted_url)
    assert once_url == "https://[REDACTED-SECRET]@[REDACTED-IP]:8080/v1?ok=1"
    assert _privacy.sanitize_log_text(once_url) == once_url
    assert _privacy.sanitize_log_text("https://[REDACTED-IP]:8443/hook") == "https://[REDACTED-IP]:8443/hook"
    assert _privacy.redact_target_ip(123) == "[INVALID]"  # type: ignore[arg-type]

    # 2. Reparse tag precision (broken symlink, OneDrive cloud tag vs NTFS junction)
    dangling = tmp_path / "dangling_link"
    monkeypatch.setattr(_privacy.os.path, "islink", lambda p: str(p) == str(dangling))
    monkeypatch.setattr(_privacy.os, "lstat", lambda p: (_ for _ in ()).throw(OSError("dangling")) if str(p) == str(dangling) else types.SimpleNamespace(
        st_mode=0o100644,
        st_file_attributes=0x400,
        st_reparse_tag=0x9000101A if "onedrive" in str(p) else (0xA0000003 if "junction" in str(p) else 0),
    ))
    assert _privacy.is_symlink_or_reparse(str(dangling)) is True
    assert _privacy.is_symlink_or_reparse(str(tmp_path / "onedrive_file.csv")) is False
    assert _privacy.is_symlink_or_reparse(str(tmp_path / "junction_dir")) is True

    # Reset lstat/islink back to normal for file operations below
    monkeypatch.undo()

    # 3. Dynamic _MAX_PIPELINE_BYTES input cap
    small_csv = tmp_path / "small.csv"
    small_csv.write_text("a,b\n1,2\n", encoding="utf-8")
    big_csv = tmp_path / "big.csv"
    big_csv.write_text("a,b\n" + ("1234567890,abcdefghij\n" * 3), encoding="utf-8")
    monkeypatch.setattr(_privacy, "_MAX_PIPELINE_BYTES", 16)
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        _privacy.validate_safe_input_path(str(big_csv))
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        execute_columnar_stats_profiler(str(big_csv))
    assert _privacy.validate_safe_input_path(str(small_csv)) == str(small_csv)
    monkeypatch.undo()

    # 4. atomic_binary_write fsync + rollback preservation
    existing_out = tmp_path / "atomic_target.txt"
    existing_out.write_bytes(b"ORIGINAL")
    fsync_calls = []
    real_fsync = _privacy.os.fsync
    monkeypatch.setattr(_privacy.os, "fsync", lambda fd: (fsync_calls.append(fd), real_fsync(fd))[1])
    _privacy.atomic_write_text(str(existing_out), "UPDATED")
    assert existing_out.read_bytes() == b"UPDATED"
    assert len(fsync_calls) == 1
    with pytest.raises(RuntimeError, match="boom"):
        with _privacy.atomic_binary_write(str(existing_out)) as fh:
            fh.write(b"CORRUPT")
            raise RuntimeError("boom")
    assert existing_out.read_bytes() == b"UPDATED"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".pipeline_") and p.name.endswith(".tmp")]
    monkeypatch.undo()

    # 5. Bool schema minimum/maximum + bool max_sample_rows + type/ctl guards across tools
    assert _validate_against_schema(5, {"type": "integer", "maximum": True}) == []
    assert _validate_against_schema(0, {"type": "integer", "minimum": True}) == []
    assert _validate_against_schema("ok", {"type": "string", "maxLength": False}) == []

    with pytest.raises(ValueError, match="max_sample_rows"):
        execute_columnar_stats_profiler(str(small_csv), max_sample_rows=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="table_name"):
        execute_sqlite_batch_loader(":memory:", 123, str(small_csv))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fields"):
        execute_data_anonymizer_pseudonymizer(str(small_csv), fields="a")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="format_type"):
        log_file = tmp_path / "app.log"
        log_file.write_text('127.0.0.1 - - [10/Oct/2000:13:55:36 -0700] "GET / HTTP/1.0" 200 10\n', encoding="utf-8")
        execute_log_regex_slicer(str(log_file), format_type=999)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="target_encoding"):
        execute_text_encoding_normalizer(str(small_csv), target_encoding="utf-8\x00")
    with pytest.raises(ValueError, match="output_format"):
        json_in = tmp_path / "in.json"
        json_in.write_text('{"k": 1}', encoding="utf-8")
        execute_xml_yaml_json_converter(str(json_in), str(tmp_path / "out.json"), output_format="json\x07")
    with pytest.raises(ValueError, match="key_column"):
        execute_dataset_diff_engine(str(small_csv), str(small_csv), key_column="k\x00")

    # 6. Symlink output/input rejection across newly wired tools
    sym_target = tmp_path / "sym_guard"
    monkeypatch.setattr(_privacy.os.path, "islink", lambda p: str(p) == str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_xml_yaml_json_converter(str(json_in), str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_log_regex_slicer(str(log_file), format_type="common", output_path=str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_text_encoding_normalizer(str(small_csv), output_path=str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_dataset_diff_engine(str(small_csv), str(small_csv), output_path=str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_json_schema_validator_repair(str(json_in), output_path=str(sym_target))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_phone_email_normalizer(input_path=str(sym_target))
    monkeypatch.undo()

    # 7. Missing input_path raises + scrubbed stderr in phone_email_normalizer.main
    missing_secret = tmp_path / "203.0.113.44" / "token=supersecret99.csv"
    with pytest.raises(FileNotFoundError):
        execute_phone_email_normalizer(input_path=str(missing_secret))
    rc = phone_email_main(["--input", str(missing_secret)])
    assert rc == 1
    err_out = capsys.readouterr().err
    assert "supersecret99" not in err_out
    assert "203.0.113.44" not in err_out
    assert "[REDACTED-IP]" in err_out


def test_cycle_363_nonnumeric_port_ancestor_junctions_and_regex_validation(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify nonnumeric-port secret scrubbing, ancestor NTFS junction guards, and invalid regex handling."""
    import os
    from types import SimpleNamespace
    import pytest
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.log_regex_slicer import execute_log_regex_slicer
    from data_pipeline_automation.tools.sqlite_batch_loader import execute_sqlite_batch_loader

    # 1. Privacy scrubbing for http.client nonnumeric-port credential leaks, X-Auth/CSRF tokens, and non-str inputs
    leaked = (
        "InvalidURL: nonnumeric port: 'etl:s3cr3t@198.51.100.77' | "
        "X-Auth-Token: hdr_etl1 | X-CSRF-Token: hdr_csrf2 | session_token=sess_etl3"
    )
    scrubbed = _privacy.sanitize_log_text(leaked)
    assert _privacy.sanitize_log_text(scrubbed) == scrubbed
    for secret in ("etl:s3cr3t", "hdr_etl1", "hdr_csrf2", "sess_etl3", "198.51.100.77"):
        assert secret not in scrubbed
    assert "[REDACTED-SECRET]@" in scrubbed
    assert _privacy.sanitize_log_text(None) == ""  # type: ignore[arg-type]
    assert _privacy.is_local_ip(None) is False  # type: ignore[arg-type]
    assert _privacy.is_public_ip(None) is False  # type: ignore[arg-type]

    # 2. Ancestor NTFS junction blocking across input/output validation, atomic write & SQLite batch loader
    junc_dir = tmp_path / "junc_parent"
    junc_dir.mkdir()
    sample_csv = tmp_path / "rows.csv"
    sample_csv.write_text("id,name\n1,alice\n", encoding="utf-8")
    nested_csv = junc_dir / "nested.csv"
    nested_csv.write_text("id,name\n1,bob\n", encoding="utf-8")

    orig_lstat = os.lstat

    def _fake_lstat(p: object):
        if Path(p) == junc_dir:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=0xA0000003)
        return orig_lstat(p)

    monkeypatch.setattr(os.path, "islink", lambda _p: False)
    monkeypatch.setattr(os, "lstat", _fake_lstat)
    assert _privacy.has_symlink_or_reparse_ancestor(nested_csv) is True
    with pytest.raises(ValueError, match="symlink/reparse"):
        _privacy.validate_safe_input_path(str(nested_csv))
    with pytest.raises(ValueError, match="symlink/reparse"):
        _privacy.validate_safe_output_path(str(junc_dir / "sub" / "out.csv"))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_sqlite_batch_loader(str(junc_dir / "sub" / "etl.db"), "users", str(sample_csv))
    monkeypatch.undo()

    # 3. Log regex slicer rejects malformed custom_regex cleanly with ValueError
    log_file = tmp_path / "sample.log"
    log_file.write_text("hello world\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid custom_regex pattern"):
        execute_log_regex_slicer(str(log_file), format_type="custom", custom_regex="[unclosed")


def test_cycle_391_zone_ipv6_xsrf_schema_bool_return_and_anonymizer_guards(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify bracketed/%zone IPv6 + XSRF scrubbing, bool early-return in schema validator, and anonymizer edge guards."""
    import os
    import stat
    from types import SimpleNamespace
    import pytest
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.data_anonymizer_pseudonymizer import (
        _anonymize_val,
        execute_data_anonymizer_pseudonymizer,
    )
    from data_pipeline_automation.tools.json_schema_validator_repair import _validate_against_schema

    # 1. Bracketed/%zone IPv6 & XSRF token redaction + S_ISLNK without st_mode error
    assert _privacy.is_local_ip("[fe80::1%eth0]") is True
    assert _privacy.is_local_ip("[::1]") is True
    assert _privacy.is_public_ip("[2001:db8::1%eth0]") is True
    assert _privacy.is_public_ip("[fe80::1%eth0]") is False

    raw = (
        "peer=[2001:db8::1%eth0] bare=2001:db8::2%wlan0 mapped=::ffff:203.0.113.5%eth0 "
        "local=[fe80::1%eth0] hdr='X-XSRF-Token: xsrf_tok_1' --x-xsrf-token=xsrf_tok_2 csrftoken=csrf_tok_3"
    )
    cleaned = _privacy.sanitize_log_text(raw)
    assert _privacy.sanitize_log_text(cleaned) == cleaned
    for leak in ("2001:db8::1", "2001:db8::2", "203.0.113.5", "xsrf_tok_1", "xsrf_tok_2", "csrf_tok_3", "[[REDACTED-IP]]"):
        assert leak not in cleaned
    assert "local=[fe80::1%eth0]" in cleaned
    assert "peer=[REDACTED-IP]" in cleaned
    assert "bare=[REDACTED-IP]" in cleaned
    assert "mapped=[REDACTED-IP]" in cleaned

    sample_file = tmp_path / "stub.csv"
    sample_file.write_text("k\nv\n", encoding="utf-8")
    monkeypatch.setattr(os.path, "islink", lambda _p: False)
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample_file) is True
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample_file) is False
    monkeypatch.undo()

    # 2. Schema validation returns single type error on bool without cascading into enum checks
    schema_errs = _validate_against_schema(True, {"type": "integer", "enum": [1, 2]})
    assert len(schema_errs) == 1
    assert "Expected integer, got boolean" in schema_errs[0]

    # 3. Data anonymizer preserves blank whitespace without hashing, blocks bad salt/fields, and rejects headerless CSV
    assert _anonymize_val("   ", "hash", "salt1") == ""
    assert _anonymize_val("   ", "redact", "salt1") == ""
    with pytest.raises(ValueError, match="fields"):
        execute_data_anonymizer_pseudonymizer(str(sample_file), fields=[123])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="salt"):
        execute_data_anonymizer_pseudonymizer(str(sample_file), fields=["k"], salt=123)  # type: ignore[arg-type]
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Empty CSV file"):
        execute_data_anonymizer_pseudonymizer(str(empty_csv), fields=["k"], output_path=str(tmp_path / "out.csv"))


def test_cycle_415_apikey_toctou_bounded_json_reads_schema_dict_and_dedupe_column_guards(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify ApiKey/Api-Key scrubbing, fail-closed ancestor + atomic TOCTOU, bounded input read cap, schema non-dict guard, and dedupe column checks."""
    import pytest
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.csv_excel_deduper_transformer import execute_csv_excel_deduper_transformer
    from data_pipeline_automation.tools.json_schema_validator_repair import execute_json_schema_validator_repair

    # 1. ApiKey / Api-Key scrubbing + idempotence + --api-key separation
    sample = (
        "Authorization: ApiKey Secret~Key_987654 "
        "Proxy-Authorization: Api-Key Proxy~Secret_1234 "
        "standalone ApiKey standAlone~Key12345 "
        "--api-key cliSecret99 "
        "token=ApiKey [REDACTED-SECRET]"
    )
    once = _privacy.sanitize_log_text(sample)
    assert once == _privacy.sanitize_log_text(once)
    for leak in ("Secret~Key_987654", "Proxy~Secret_1234", "standAlone~Key12345", "cliSecret99"):
        assert leak not in once

    # 2. Fail-closed ancestor guard & pre-os.replace TOCTOU check in atomic_binary_write
    assert _privacy.has_symlink_or_reparse_ancestor(None) is True
    assert _privacy.has_symlink_or_reparse_ancestor("bad\x00path") is True
    out_file = tmp_path / "toctou.json"
    calls = {"n": 0}
    real_has_anc = _privacy.has_symlink_or_reparse_ancestor

    def _toctou_anc(p):
        calls["n"] += 1
        if str(p).endswith("toctou.json") and calls["n"] >= 3:
            return True
        return real_has_anc(p)

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", _toctou_anc)
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.atomic_write_text(str(out_file), "{}")

    # 3. read_safe_input_bytes enforces bounded cap against TOCTOU file growth + non-dict schema rejection
    src_json = tmp_path / "data.json"
    src_json.write_text('{"id": 1}', encoding="utf-8")
    list_schema = tmp_path / "bad_schema.json"
    list_schema.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        execute_json_schema_validator_repair(input_path=str(src_json), schema_path=str(list_schema))

    real_open = open

    class _GrowingFile:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return b"{" * 65

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "_MAX_PIPELINE_BYTES", 64)
        mp.setattr("builtins.open", lambda *a, **k: _GrowingFile() if str(a[0]) == str(src_json) else real_open(*a, **k))
        with pytest.raises(ValueError, match="maximum allowed size"):
            execute_json_schema_validator_repair(input_path=str(src_json))

    # 4. CSV deduper rejects scalar str & unknown typo columns before dropping dataset rows
    csv_in = tmp_path / "leads.csv"
    csv_in.write_text("email,name\na@example.com,Alice\nb@example.com,Bob\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sequence"):
        execute_csv_excel_deduper_transformer(input_path=str(csv_in), dedupe_columns="email")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown dedupe_columns"):
        execute_csv_excel_deduper_transformer(input_path=str(csv_in), dedupe_columns=["emial"])


def test_cycle_439_hyphen_prose_cli_flags_fail_closed_toctou_and_safe_stream_readers(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify hyphenated prose preservation, CLI flag scrubbing, fail-closed lstat, dual lstat/fstat S_ISREG, and shared open_safe_input_text/read_safe_input_text across pipeline tools."""
    import os
    import stat
    from types import SimpleNamespace
    import pytest
    from data_pipeline_automation.tools import (
        _privacy,
        columnar_stats_profiler,
        log_regex_slicer,
        xml_yaml_json_converter,
    )

    sample = (
        "prose: non-bearer header, non-basic item, non-token value, non-api-key header, non-secret value | "
        "-api-key cliTok1 -token=cliTok2 --secret cliTok3 token=ApiKey Secret~Auth99"
    )
    once = _privacy.sanitize_log_text(sample)
    assert once == _privacy.sanitize_log_text(once)
    for kept in ("non-bearer header", "non-basic item", "non-token value", "non-api-key header", "non-secret value", "token=ApiKey [REDACTED-SECRET]"):
        assert kept in once
    for leak in ("cliTok1", "cliTok2", "cliTok3", "Secret~Auth99"):
        assert leak not in once

    assert _privacy.is_symlink_or_reparse(None) is True
    assert _privacy.is_symlink_or_reparse("   ") is True
    assert _privacy.is_symlink_or_reparse("bad\x00path") is True
    assert _privacy.is_symlink_or_reparse(tmp_path / "missing_dataset.csv") is False

    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("col\n1\n", encoding="utf-8")
    json_file = tmp_path / "sample.json"
    json_file.write_text('{"ok": true}', encoding="utf-8")
    log_file = tmp_path / "access.log"
    log_file.write_text('127.0.0.1 - alice [10/Oct/2000:13:55:36 -0700] "GET / HTTP/1.0" 200 10\n', encoding="utf-8")

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", lambda _p: (_ for _ in ()).throw(PermissionError("denied")))
        assert _privacy.is_symlink_or_reparse(csv_file) is True

    fifo_stub = SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_file_attributes=0, st_ino=10, st_dev=1, st_size=12)
    reg_stub = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0, st_ino=20, st_dev=1, st_size=12)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: fifo_stub)
        with pytest.raises(ValueError, match="non-regular"):
            columnar_stats_profiler.execute_columnar_stats_profiler(str(csv_file))
        with pytest.raises(ValueError, match="non-regular"):
            log_regex_slicer.execute_log_regex_slicer(str(log_file))
        with pytest.raises(ValueError, match="non-regular"):
            xml_yaml_json_converter.execute_xml_yaml_json_converter(str(json_file), output_path=str(tmp_path / "out.yaml"))

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: reg_stub)
        mp.setattr(os, "fstat", lambda _fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_ino=999, st_dev=1, st_size=12))
        with pytest.raises(ValueError, match="concurrently"):
            columnar_stats_profiler.execute_columnar_stats_profiler(str(csv_file))
        with pytest.raises(ValueError, match="concurrently"):
            xml_yaml_json_converter.execute_xml_yaml_json_converter(str(json_file), output_path=str(tmp_path / "out.yaml"))


def test_cycle_464_hyphen_prose_kv_anonymizer_zero_yaml_quotes_and_normalizer_guards() -> None:
    """Verify hyphenated prose & non-secret KV guards, numeric zero anonymization, non-str normalizer safety, and YAML 1.1 / E.164 / CR+TAB quoting."""
    from data_pipeline_automation.tools import (
        _privacy,
        data_anonymizer_pseudonymizer as anon_mod,
        phone_email_normalizer as norm_mod,
        xml_yaml_json_converter as conv_mod,
    )

    sample = (
        "notes: non-bearer check-up, basic check-up complete, token pre-flight passed, "
        "apikey rotation schedule, api-key read-only mode, non-secret=keepme, non-token=safe | "
        "real node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 secret=topSecret12"
    )
    once = _privacy.sanitize_log_text(sample)
    assert once == _privacy.sanitize_log_text(once)
    for kept in (
        "non-bearer check-up",
        "basic check-up complete",
        "token pre-flight passed",
        "apikey rotation schedule",
        "api-key read-only mode",
        "non-secret=keepme",
        "non-token=safe",
    ):
        assert kept in once
    for secret in ("tokNode88", "Secret-Auth99", "ab_cd12", "topSecret12"):
        assert secret not in once

    hashed_zero = anon_mod._anonymize_val(0, "hash", "salt123")  # type: ignore[arg-type]
    assert len(hashed_zero) == 16 and hashed_zero != ""
    assert anon_mod._anonymize_val(None, "hash", "salt123") == ""  # type: ignore[arg-type]

    assert norm_mod.normalize_email(None)["valid"] is False
    assert norm_mod.normalize_email(12345)["valid"] is False
    assert norm_mod.normalize_phone(None, default_country=None)["inferred_country"] == "US"  # type: ignore[arg-type]
    assert norm_mod.normalize_phone(False, default_country="EG")["valid"] is False

    assert conv_mod._format_yaml_val("yes") == '"yes"'
    assert conv_mod._format_yaml_val("+201012345678") == '"+201012345678"'
    assert conv_mod._format_yaml_val("a\rb\tc") == '"a\\rb\\tc"'
    assert conv_mod._format_yaml_val(float("nan")) == '"nan"'


def test_cycle_485_hyphen_kv_compound_schema_union_const_bounds_and_sqlite_sparse_json(tmp_path: Path) -> None:
    """Verify hyphenated KV preservation/redaction, union/const/exclusive bounds JSON Schema, and sparse JSON SQLite loads."""
    import json
    import sqlite3
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.json_schema_validator_repair import (
        _validate_against_schema,
        execute_json_schema_validator_repair,
    )
    from data_pipeline_automation.tools.sqlite_batch_loader import execute_sqlite_batch_loader

    sample = (
        "non-secret=keepme non-token=safe non-password=keep non-auth=keep "
        "basic check-up complete token pre-flight passed api-key read-only mode "
        "node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 "
        "app-token=\"HyphenTok88\" helper-203.0.113.77-token=secretVal99.cmd auth=AuthPass99"
    )
    cleaned = _privacy.sanitize_log_text(sample)
    assert _privacy.sanitize_log_text(cleaned) == cleaned
    for kept in (
        "non-secret=keepme",
        "non-token=safe",
        "non-password=keep",
        "non-auth=keep",
        "basic check-up complete",
        "token pre-flight passed",
        "api-key read-only mode",
    ):
        assert kept in cleaned
    for leak in ("tokNode88", "Secret-Auth99", "ab_cd12", "HyphenTok88", "secretVal99", "AuthPass99", "203.0.113.77"):
        assert leak not in cleaned
    assert "node[foo-Bearer [REDACTED-SECRET]]" in cleaned
    assert 'app-token="[REDACTED-SECRET]"' in cleaned
    assert "helper-[REDACTED-IP]-token=[REDACTED-SECRET]" in cleaned
    assert "auth=[REDACTED-SECRET]" in cleaned

    union_schema = {
        "type": "object",
        "required": ["ver", "note", "ratio"],
        "properties": {
            "ver": {"const": 1},
            "note": {"type": ["string", "null"]},
            "ratio": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 10},
        },
    }
    assert _validate_against_schema({"ver": 1, "note": None, "ratio": 2.5}, union_schema) == []
    assert _validate_against_schema({"ver": True, "note": "ok", "ratio": 0}, union_schema) != []
    bad_file = tmp_path / "bad_union.json"
    schema_file = tmp_path / "union_schema.json"
    bad_file.write_text(json.dumps({"ver": 1, "note": 42, "ratio": 10}), encoding="utf-8")
    schema_file.write_text(json.dumps(union_schema), encoding="utf-8")
    res_bad = execute_json_schema_validator_repair(str(bad_file), schema_path=str(schema_file), repair=False)
    assert res_bad["valid"] is False
    assert any("['string', 'null']" in e for e in res_bad["validation_errors"])
    assert any("exclusiveMaximum" in e for e in res_bad["validation_errors"])

    sparse_json = tmp_path / "sparse.json"
    sparse_db = tmp_path / "sparse.db"
    sparse_json.write_text(
        json.dumps(
            [
                {"id": 1, "name": "علي"},
                {"id": 2, "name": "عمر", "email": "omar@example.com", "score": 95},
                {"id": 3, "score": None},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    load_res = execute_sqlite_batch_loader(str(sparse_db), "contacts", str(sparse_json))
    assert load_res["columns"] == ["id", "name", "email", "score"]
    assert load_res["rows_inserted"] == 3
    conn = sqlite3.connect(str(sparse_db))
    try:
        pragma_rows = conn.execute('PRAGMA table_info("contacts")').fetchall()
        col_types = {r[1]: r[2] for r in pragma_rows}
        assert col_types["score"] == "INTEGER"
        db_rows = conn.execute('SELECT id, name, email, score FROM "contacts" ORDER BY id').fetchall()
        assert db_rows == [(1, "علي", None, None), (2, "عمر", "omar@example.com", 95), (3, None, None, None)]
    finally:
        conn.close()


def test_cycle_506_query_redaction_namespaced_xml_sparse_diff_and_empty_outputs(tmp_path: Path) -> None:
    """Verify query-param boundary preservation, namespaced XML stripping, sparse JSON diff schema discovery, and non-empty file writes on 0-row inputs."""
    import json
    import pytest
    from data_pipeline_automation.tools import _privacy
    from data_pipeline_automation.tools.dataset_diff_engine import execute_dataset_diff_engine
    from data_pipeline_automation.tools.log_regex_slicer import execute_log_regex_slicer
    from data_pipeline_automation.tools.phone_email_normalizer import execute_phone_email_normalizer
    from data_pipeline_automation.tools.xml_yaml_json_converter import execute_xml_yaml_json_converter

    # 1. URL query secret scrubbing preserves subsequent query parameters (&next=ok&page=2)
    raw_url = "GET https://api.example.com/hook?token=SecTok99&next=ok&api_key=Abc~123&page=2 from 203.0.113.99"
    cleaned = _privacy.sanitize_log_text(raw_url)
    assert cleaned == _privacy.sanitize_log_text(cleaned)
    assert "SecTok99" not in cleaned
    assert "Abc~123" not in cleaned
    assert "203.0.113.99" not in cleaned
    assert "token=[REDACTED-SECRET]&next=ok&api_key=[REDACTED-SECRET]&page=2" in cleaned

    # 2. Namespaced XML strips Clark prefixes in JSON and XML round-trips
    ns_xml = tmp_path / "feed.xml"
    ns_xml.write_text(
        '<ns:feed xmlns:ns="https://example.com/ns" ns:ver="2">'
        "<ns:item id=\"1\">أهلا</ns:item>"
        "<ns:item id=\"2\">مرحبا</ns:item>"
        "</ns:feed>",
        encoding="utf-8",
    )
    out_json = tmp_path / "feed.json"
    execute_xml_yaml_json_converter(str(ns_xml), str(out_json), output_format="json")
    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert "feed" in parsed
    assert parsed["feed"]["@attributes"]["ver"] == "2"
    assert len(parsed["feed"]["item"]) == 2
    assert parsed["feed"]["item"][0]["#text"] == "أهلا"

    # 3. phone_email_normalizer writes header-only CSV & avoids duplicate headers on idempotent re-run
    empty_leads = tmp_path / "empty_leads.csv"
    empty_leads.write_text("name,phone,email\n", encoding="utf-8")
    empty_out = tmp_path / "empty_norm.csv"
    res_empty = execute_phone_email_normalizer(input_path=str(empty_leads), output_path=str(empty_out))
    assert res_empty["rows_processed"] == 0
    assert empty_out.is_file()
    assert empty_out.read_text(encoding="utf-8").splitlines()[0] == (
        "name,phone,email,normalized_phone,phone_valid,normalized_email,email_valid"
    )

    rerun_in = tmp_path / "rerun.csv"
    rerun_in.write_text(
        "normalized_phone,phone,email\n,+201012345678,A@EXAMPLE.COM\n",
        encoding="utf-8",
    )
    rerun_out = tmp_path / "rerun_out.csv"
    execute_phone_email_normalizer(input_path=str(rerun_in), output_path=str(rerun_out), default_country="EG")
    rerun_lines = rerun_out.read_text(encoding="utf-8").splitlines()
    assert rerun_lines[0].count("normalized_phone") == 1
    assert "a@example.com" in rerun_lines[1]

    # 4. log_regex_slicer always creates requested output file on zero matches (both JSON & CSV)
    nomatch_log = tmp_path / "nomatch.log"
    nomatch_log.write_text("unstructured debug notice\n", encoding="utf-8")
    empty_log_json = tmp_path / "nomatch.json"
    empty_log_csv = tmp_path / "nomatch.csv"
    res_json = execute_log_regex_slicer(str(nomatch_log), format_type="common", output_path=str(empty_log_json))
    res_csv = execute_log_regex_slicer(str(nomatch_log), format_type="common", output_path=str(empty_log_csv))
    assert res_json["parsed_count"] == 0 and json.loads(empty_log_json.read_text(encoding="utf-8")) == []
    assert res_csv["parsed_count"] == 0 and empty_log_csv.read_text(encoding="utf-8").splitlines()[0].startswith("client_ip,")

    # 5. dataset_diff_engine discovers columns across sparse JSON arrays and rejects mixed non-dict arrays
    base_json = tmp_path / "base.json"
    next_json = tmp_path / "next.json"
    bad_json = tmp_path / "bad_mixed.json"
    base_json.write_text(json.dumps([{"id": 1, "name": "Ali"}]), encoding="utf-8")
    next_json.write_text(
        json.dumps([{"id": 1, "name": "Ali"}, {"id": 2, "name": "Omar", "role": "admin"}]),
        encoding="utf-8",
    )
    bad_json.write_text(json.dumps([{"id": 1}, "not-an-object"]), encoding="utf-8")
    diff_res = execute_dataset_diff_engine(str(base_json), str(next_json), key_column="id")
    assert "role" in diff_res["added_columns"]
    assert diff_res["added_rows_count"] == 1
    with pytest.raises(ValueError, match="JSON objects"):
        execute_dataset_diff_engine(str(base_json), str(bad_json), key_column="id")





