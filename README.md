# Data Pipeline Automation

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Portfolio Hub](https://img.shields.io/badge/Portfolio-data--pipeline--automation-0ea5e9)](https://abdelrahmanabuzed-onepice.github.io/#data-pipeline-automation)

A modular Python toolkit for tabular data cleaning, cross-format serialization, schema validation, and database ingestion pipelines.

## Architecture

```text
[ Raw Data Sources ]
  │   ├── CSV / TSV Exports
  │   ├── Unstructured Server Logs
  │   └── Legacy Encoded Text (Windows-1256, ISO-8859)
  ▼
[ Pipeline Core Processing ]
  │   ├── Encoding Normalization (UTF-8)
  │   ├── CSV/Excel Deduplication & Trimming
  │   ├── Contact Normalization (E.164, RFC 5322)
  │   ├── PII Anonymization & Hashing (SHA-256)
  │   ├── Schema Validation & JSON Repair
  │   └── Cross-Format Conversion (XML / YAML / JSON)
  ▼
[ Destination Targets ]
  ├── Profiling Metrics & Diff Reports
  ├── Sanitized Clean Output Datasets
  └── SQLite Bulk Transaction Loader (WAL Mode)
```

## Tool Inventory

| Tool | Module | Description |
|---|---|---|
| Deduper & Transformer | `csv_excel_deduper_transformer.py` | High-throughput tabular deduplication and string case normalization |
| JSON Validator & Repair | `json_schema_validator_repair.py` | Schema validation with automated recovery for trailing commas and single quotes |
| Phone & Email Normalizer | `phone_email_normalizer.py` | Formats international phone numbers to E.164 and emails to RFC 5322 |
| SQLite Batch Loader | `sqlite_batch_loader.py` | Bulk transaction ingestion of CSV and JSON datasets into SQLite with WAL mode |
| Dataset Diff Engine | `dataset_diff_engine.py` | Row-level and column-level differential tracking between dataset revisions |
| XML/YAML/JSON Converter | `xml_yaml_json_converter.py` | Bi-directional lossless conversion across structured serialization formats |
| Data Anonymizer | `data_anonymizer_pseudonymizer.py` | Masks and pseudonymizes PII attributes using salted SHA-256 hashing |
| Columnar Stats Profiler | `columnar_stats_profiler.py` | Evaluates cardinality, missing value ratios, and distribution metrics |
| Log Regex Slicer | `log_regex_slicer.py` | Parses unstructured HTTP and application logs into structured records |
| Text Encoding Normalizer | `text_encoding_normalizer.py` | Detects legacy character sets and converts documents to clean UTF-8 |

## Quickstart

### Installation

```bash
git clone https://github.com/abdelrahmanabuzed-onepice/data-pipeline-automation.git
cd data-pipeline-automation
pip install -e .
```

### Usage Examples

Run via unified CLI dispatcher:

```bash
# Display CLI help
datapipeline-cli --help

# Deduplicate a CSV file
datapipeline-cli dedupe --input raw_data.csv --output cleaned_data.csv --dedupe-columns email

# Validate and repair malformed JSON
datapipeline-cli json-repair --input payload.json --output repaired.json

# Ingest dataset into SQLite database
datapipeline-cli sqlite-loader --db analytics.db --table events --input events.csv
```

Or execute individual tool scripts directly:

```bash
python src/data_pipeline_automation/tools/columnar_stats_profiler.py --input data.csv
```

## Testing

Execute the unit test suite using pytest:

```bash
pytest tests/
```

## Author & Bilingual Summary (نبذة عربية)

Abdelrahman Abouzed — [GitHub `@abdelrahmanabuzed-onepice`](https://github.com/abdelrahmanabuzed-onepice) • [Portfolio Hub (`#data-pipeline-automation`)](https://abdelrahmanabuzed-onepice.github.io/#data-pipeline-automation) • [100 Python Automation Arsenal](https://github.com/abdelrahmanabuzed-onepice/100-python-automation-arsenal) • [Developer Velocity Suite](https://github.com/abdelrahmanabuzed-onepice/developer-velocity-suite).

**بالعربية:** أدوات معالجة البيانات وتنظيف ملفات CSV/Excel العربية مع الحماية من حقن الصيغ والتحويل الآمن بين XML/YAML/JSON وتنقية السجلات (`[REDACTED-IP]`).
