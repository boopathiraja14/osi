"""
Builds a local DuckDB database (data/oprisk.duckdb) from the datasets
defined in osi/oprisk_semantic_model.yaml (the OSI/Apache Ossie-conformant
semantic model -- see build_osi_model.py for how it's generated), then
inserts a small set of illustrative sample rows so the MCP server's
`run_sql` / `run_sql_template` tools work out of the box.

Note: OSI's core Field schema has no native "data type" property (a field is
just a name + expression + optional dimension/label/description/ai_context/
custom_extensions). Physical SQL type is carried in each field's
custom_extensions under vendor_name "COMMON" as {"sql_type": "..."} --
this script reads that back out to build CREATE TABLE DDL.

Run:  python seed_db.py
"""
from __future__ import annotations

import json
import os

import duckdb
import yaml

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSI_MODEL_PATH = os.path.join(BASE_DIR, "osi", "oprisk_semantic_model.yaml")
DB_PATH = os.path.join(BASE_DIR, "data", "oprisk.duckdb")

TYPE_MAP = {
    "string": "VARCHAR",
    "text": "VARCHAR",
    "enum": "VARCHAR",
    "integer": "INTEGER",
    "decimal": "DOUBLE",
    "date": "DATE",
    "datetime": "TIMESTAMP",
    "boolean": "BOOLEAN",
}


def load_datasets() -> list[dict]:
    with open(OSI_MODEL_PATH) as f:
        doc = yaml.safe_load(f)
    return doc["semantic_model"][0]["datasets"]


def _field_sql_type(field: dict) -> str:
    for ext in field.get("custom_extensions", []) or []:
        if ext.get("vendor_name") == "COMMON":
            data = json.loads(ext["data"])
            return TYPE_MAP.get(data.get("sql_type"), "VARCHAR")
    return "VARCHAR"


def _field_nullable(field: dict) -> bool:
    for ext in field.get("custom_extensions", []) or []:
        if ext.get("vendor_name") == "COMMON":
            data = json.loads(ext["data"])
            return data.get("nullable", True)
    return True


def create_tables(con: duckdb.DuckDBPyConnection, datasets: list[dict]) -> None:
    for ds in datasets:
        cols_sql = []
        for field in ds["fields"]:
            sql_type = _field_sql_type(field)
            nullability = "" if not _field_nullable(field) else ""
            not_null = "" if _field_nullable(field) else " NOT NULL"
            cols_sql.append(f'"{field["name"]}" {sql_type}{not_null}')
        pk_cols = ds["primary_key"]
        cols_sql.append(f'PRIMARY KEY ({", ".join(pk_cols)})')
        ddl = f'CREATE OR REPLACE TABLE {ds["name"]} (\n  ' + ",\n  ".join(cols_sql) + "\n);"
        con.execute(ddl)
        print(f"created table {ds['name']}")


SAMPLE_DATA = {
    "event_type_taxonomy": [
        ("EL2-701", "EL1-EDPM", "Execution, Delivery and Process Management", "EL2-701A", "Transaction Capture, Execution & Maintenance", "Errors in trade/transaction processing", "Basel II Annex 9"),
        ("EL2-702", "EL1-BDSF", "Business Disruption and System Failures", "EL2-702A", "Systems", "Hardware/software/telecom outages", "Basel II Annex 9"),
        ("EL2-703", "EL1-EXTFRAUD", "External Fraud", "EL2-703A", "Systems Security", "Theft, hacking, unauthorized access", "Basel II Annex 9"),
    ],
    "business_line_taxonomy": [
        ("BL-TRADSALES", "Trading and Sales", None, "Market-making, position-taking, treasury", 0.18),
        ("BL-RETAIL", "Retail Banking", None, "Retail lending and deposits", 0.12),
        ("BL-PAYSETTLE", "Payment and Settlement", None, "Payments, clearing, settlement", 0.18),
    ],
    "scenario_inventory": [
        ("SCN-2026-001", "Prolonged core banking outage", "Extended unavailability of the core banking platform preventing customer transactions for multiple days.", "EL2-702", "BL-RETAIL", "Data center failure, failed change deployment", "Failed failover test, unpatched infrastructure", "Head of Technology Risk", "approved", "2025-02-01", "2026-02-01"),
        ("SCN-2026-002", "Large-scale payment fraud ring", "Coordinated external fraud ring exploiting payment authorization weaknesses across multiple accounts.", "EL2-703", "BL-PAYSETTLE", "Weak authentication, insider collusion", "Compromised credentials at scale", "Head of Fraud Risk", "approved", "2025-03-15", "2026-03-15"),
        ("SCN-2026-003", "Mis-execution of large block trade", "Trading desk executes an erroneous large block trade due to a fat-finger error with no effective pre-trade control.", "EL2-701", "BL-TRADSALES", "Manual order entry, control override", "Missing pre-trade limit check", "Head of Trading Risk", "under_review", "2025-05-10", "2026-05-10"),
    ],
    "scenario_assessment": [
        ("ASM-0001", "SCN-2026-001", "2026-01-15", 9, 0.5, 5000000, 25000000, 120000000, "USD", 0.999, "inherent", "Based on 2019 industry outage precedent and internal BIA."),
        ("ASM-0002", "SCN-2026-001", "2026-01-15", 9, 0.3, 2000000, 10000000, 60000000, "USD", 0.999, "residual", "Reflects DR site and failover improvements completed in 2025."),
        ("ASM-0003", "SCN-2026-002", "2026-02-10", 7, 1.0, 3000000, 15000000, 80000000, "USD", 0.999, "inherent", "Based on ORX external benchmark for similar-sized institutions."),
        ("ASM-0004", "SCN-2026-003", "2026-03-01", 6, 2.0, 1000000, 8000000, 40000000, "USD", 0.999, "inherent", "Desk-level expert judgement, no historical internal precedent."),
    ],
    "control_assessment": [
        ("CTL-0001", "SCN-2026-001", "Automated failover to DR site", "corrective", "effective", "partially_effective", "2025-11-01", "Head of Infrastructure"),
        ("CTL-0002", "SCN-2026-002", "Real-time transaction monitoring", "detective", "effective", "effective", "2026-01-10", "Head of Fraud Ops"),
        ("CTL-0003", "SCN-2026-003", "Pre-trade limit checks", "preventive", "partially_effective", "ineffective", "2024-06-01", "Head of Trading Ops"),
    ],
    "loss_distribution_parameters": [
        ("PRM-0001", "SCN-2026-001", "poisson", 0.05, "lognormal", 16.0, 1.1, None, "bayesian_expert_elicitation", "2026-01-20"),
        ("PRM-0002", "SCN-2026-002", "negative_binomial", 0.2, "lognormal", 15.5, 1.3, None, "maximum_likelihood", "2026-02-15"),
        ("PRM-0003", "SCN-2026-003", "poisson", 0.1, "lognormal", 15.0, 1.5, None, "bayesian_expert_elicitation", "2026-03-05"),
    ],
    "internal_loss_events": [
        ("EVT-0001", "EL2-702", "BL-RETAIL", "SCN-2026-001", "2025-08-02", "2025-08-01", 4200000, 500000, 3700000, "USD", "Regional data center cooling failure, 6-hour outage.", "closed"),
        ("EVT-0002", "EL2-703", "BL-PAYSETTLE", "SCN-2026-002", "2025-11-20", "2025-11-18", 2100000, 900000, 1200000, "USD", "Card-not-present fraud ring across 400 accounts.", "closed"),
    ],
    "external_loss_reference": [
        ("EXT-0001", "orx_consortium", "EL2-702", "BL-RETAIL", "North America", 95000000, "2019-07-19", "Major cloud provider multi-day outage impacting retail banking.", 1.1),
        ("EXT-0002", "orx_consortium", "EL2-703", "BL-PAYSETTLE", "Europe", 60000000, "2021-03-10", "Large-scale card fraud ring across multiple issuers.", 0.9),
    ],
    "key_risk_indicators": [
        ("KRI-0001", "SCN-2026-001", "Core banking downtime minutes/month", "Sum of unplanned downtime minutes reported by NOC.", 5, 30, 60, 42, "2026-06-30", "deteriorating"),
        ("KRI-0002", "SCN-2026-002", "Flagged fraud transactions/day", "Count of transactions flagged by fraud monitoring rules.", 50, 150, 300, 120, "2026-07-01", "stable"),
        ("KRI-0003", "SCN-2026-003", "Pre-trade limit override count/month", "Number of manual overrides of pre-trade limit checks.", 2, 8, 15, 11, "2026-07-05", "deteriorating"),
    ],
    "risk_register": [
        ("REG-0001", "SCN-2026-001", "critical", "high", 6000000, 60000000, 45000000, "near_limit", "2026-02-01", "2027-02-01"),
        ("REG-0002", "SCN-2026-002", "high", "medium", 3000000, 80000000, 30000000, "within_appetite", "2026-03-15", "2027-03-15"),
        ("REG-0003", "SCN-2026-003", "high", "high", 4000000, 40000000, 25000000, "breach", "2026-03-01", "2026-09-01"),
    ],
}


def insert_sample_data(con: duckdb.DuckDBPyConnection) -> None:
    for table, rows in SAMPLE_DATA.items():
        if not rows:
            continue
        placeholders = ", ".join(["?"] * len(rows[0]))
        con.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
        print(f"inserted {len(rows)} sample rows into {table}")


def main():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    datasets = load_datasets()
    con = duckdb.connect(DB_PATH)
    create_tables(con, datasets)
    insert_sample_data(con)
    con.close()
    print(f"\nSeeded database at {DB_PATH}")


if __name__ == "__main__":
    main()
