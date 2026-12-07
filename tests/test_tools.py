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
        r"auth='Authorization: Bearer github_pat_1234567890abcdef' path=C:\Users\nuns\d C:\Users\Public\ok"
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


