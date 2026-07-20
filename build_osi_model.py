"""
Converts schemas/*.yaml (our original per-table typedefs) into a single
OSI (Open Semantic Interchange / Apache Ossie) v0.1.1-conformant document.

Structure verified against the actual shipped reference example:
https://github.com/open-semantic-interchange/OSI/blob/main/examples/tpcds_semantic_model.yaml
(not just core-spec/spec.yaml's abstract description, which renders
ambiguously through markdown and hides that `semantic_model` is a list and
`ai_context` is an object, not a string).

Key structural facts taken from the reference example:
  - top-level document = {version: "0.1.1", semantic_model: [ {...} ]}
  - semantic_model is a LIST (one semantic model per list entry)
  - ai_context is always an OBJECT: {instructions: "..."} at the model level,
    {synonyms: [...]} at dataset/field/relationship/metric level
  - primary_key is a FLAT list of column names: [col1, col2] for composite
  - unique_keys is a list of lists: one list per candidate key
  - custom_extensions[].data is a JSON string (single-line or block scalar)

Run: python build_osi_model.py
Output: osi/oprisk_semantic_model.yaml
"""
import glob
import json
import os

import yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCHEMAS_DIR = os.path.join(BASE_DIR, "schemas")
OUT_PATH = os.path.join(BASE_DIR, "osi", "oprisk_semantic_model.yaml")

DIMENSION_TYPES = {"string", "enum", "date", "datetime", "boolean", "text"}
TIME_TYPES = {"date", "datetime"}


def load_table_specs():
    specs = []
    for path in sorted(glob.glob(os.path.join(SCHEMAS_DIR, "*.yaml"))):
        if os.path.basename(path).startswith("_"):
            continue
        with open(path) as f:
            specs.append(yaml.safe_load(f))
    return specs


def to_osi_field(col: dict) -> dict:
    field = {
        "name": col["name"],
        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": col["name"]}]},
    }
    if col.get("description"):
        field["description"] = col["description"].strip()
    if col["type"] in DIMENSION_TYPES:
        field["dimension"] = {"is_time": col["type"] in TIME_TYPES}

    synonyms = []
    if col.get("semantic_uri"):
        synonyms.append(col["semantic_uri"])
    if synonyms:
        field["ai_context"] = {"synonyms": synonyms}

    ext = {"sql_type": col["type"]}
    if col.get("semantic_uri"):
        ext["semantic_uri"] = col["semantic_uri"]
    if col.get("unit"):
        ext["unit"] = col["unit"]
    if col.get("enum_values"):
        ext["enum_values"] = col["enum_values"]
    if col.get("pii"):
        ext["pii"] = True
    ext["nullable"] = col.get("nullable", True)
    if ext:
        field["custom_extensions"] = [{"vendor_name": "COMMON", "data": json.dumps(ext)}]
    return field


def to_osi_dataset(spec: dict) -> dict:
    pk = spec["primary_key"]
    pk_cols = pk if isinstance(pk, list) else [pk]
    dataset = {
        "name": spec["table"],
        "source": f"oprisk.{spec['table']}",
        "primary_key": list(pk_cols),          # flat list, per reference example
        "unique_keys": [list(pk_cols)],       # copy, so yaml.dump doesn't alias/anchor it
        "description": spec.get("description", "").strip(),
        "ai_context": {
            "synonyms": (spec.get("tags", []) or [])
            + [spec.get("semantic_type", "")]
        },
        "fields": [to_osi_field(c) for c in spec["columns"]],
    }
    return dataset


def to_osi_relationships(specs: list[dict]) -> list[dict]:
    rels = []
    for spec in specs:
        for fk in spec.get("foreign_keys", []) or []:
            ref_table, ref_col = fk["references"].split(".")
            rels.append(
                {
                    "name": f"{spec['table']}__{fk['column']}__to__{ref_table}",
                    "from": spec["table"],
                    "to": ref_table,
                    "from_columns": [fk["column"]],
                    "to_columns": [ref_col],
                }
            )
    return rels


METRICS = [
    {
        "name": "expected_annual_loss",
        "expression": {
            "dialects": [
                {
                    "dialect": "ANSI_SQL",
                    "expression": (
                        "loss_distribution_parameters.frequency_lambda * "
                        "EXP(loss_distribution_parameters.severity_mu + "
                        "POWER(loss_distribution_parameters.severity_sigma, 2) / 2)"
                    ),
                }
            ]
        },
        "description": "Modeled expected annual loss per scenario: annual frequency x mean of the fitted lognormal severity distribution.",
        "ai_context": {"synonyms": ["EL", "expected loss", "annual expected loss"]},
    },
    {
        "name": "total_capital_contribution",
        "expression": {
            "dialects": [{"dialect": "ANSI_SQL", "expression": "SUM(risk_register.capital_contribution)"}]
        },
        "description": "Total operational risk capital allocated across scenarios in the risk register.",
        "ai_context": {"synonyms": ["op risk capital", "capital requirement", "total capital"]},
    },
    {
        "name": "total_unexpected_loss_var",
        "expression": {
            "dialects": [{"dialect": "ANSI_SQL", "expression": "SUM(risk_register.unexpected_loss_var_99_9)"}]
        },
        "description": "Sum of 99.9th-percentile unexpected loss (VaR) across scenarios.",
        "ai_context": {"synonyms": ["UL", "unexpected loss", "VaR 99.9"]},
    },
    {
        "name": "control_effectiveness_gap_count",
        "expression": {
            "dialects": [
                {
                    "dialect": "ANSI_SQL",
                    "expression": (
                        "COUNT(CASE WHEN control_assessment.operating_effectiveness "
                        "IN ('ineffective', 'partially_effective') THEN 1 END)"
                    ),
                }
            ]
        },
        "description": "Count of controls rated ineffective or partially effective on operating effectiveness.",
        "ai_context": {"synonyms": ["control gaps", "weak controls", "RCSA gaps"]},
    },
    {
        "name": "kri_breach_count",
        "expression": {
            "dialects": [
                {
                    "dialect": "ANSI_SQL",
                    "expression": (
                        "COUNT(CASE WHEN key_risk_indicators.current_value >= "
                        "key_risk_indicators.threshold_red THEN 1 END)"
                    ),
                }
            ]
        },
        "description": "Count of KRI readings currently in breach of their red threshold.",
        "ai_context": {"synonyms": ["KRIs in breach", "red KRIs", "risk indicator breaches"]},
    },
    {
        "name": "total_net_internal_loss",
        "expression": {
            "dialects": [{"dialect": "ANSI_SQL", "expression": "SUM(internal_loss_events.net_loss_amount)"}]
        },
        "description": "Total realized net operational risk loss (after recoveries) from internal loss events.",
        "ai_context": {"synonyms": ["actual losses", "realized losses", "net loss"]},
    },
    {
        "name": "external_severity_p99_usd",
        "expression": {
            "dialects": [
                {
                    "dialect": "ANSI_SQL",
                    "expression": (
                        "PERCENTILE_CONT(0.99) WITHIN GROUP "
                        "(ORDER BY external_loss_reference.loss_amount_usd * "
                        "COALESCE(external_loss_reference.scaling_factor, 1))"
                    ),
                }
            ]
        },
        "description": "99th percentile of scaled external/consortium loss amounts, for tail severity benchmarking.",
        "ai_context": {"synonyms": ["external tail severity", "ORX benchmark P99"]},
    },
]


def build():
    specs = load_table_specs()
    model = {
        "name": "operational_risk_scenario_analysis",
        "description": (
            "Semantic model for operational risk scenario analysis: scenario "
            "inventory, expert-judgment assessments, RCSA controls, fitted loss "
            "distributions, internal/external loss experience, KRIs, and the "
            "aggregated risk register."
        ),
        "ai_context": {
            "instructions": (
                "Use this semantic model for operational risk scenario analysis under "
                "a Basel-aligned Loss Distribution Approach (LDA). 'Scenario' means a "
                "plausible-but-severe tail event assessed via expert workshop, not a "
                "realized loss. 'Inherent' risk assumes no controls; 'residual' risk "
                "assumes controls as currently operating. Event types and business "
                "lines follow the Basel II standardized taxonomy. Join scenario_inventory "
                "to loss_distribution_parameters, scenario_assessment, control_assessment, "
                "key_risk_indicators, and risk_register via scenario_id relationships to "
                "answer most questions."
            )
        },
        "datasets": [to_osi_dataset(s) for s in specs],
        "relationships": to_osi_relationships(specs),
        "metrics": METRICS,
        "custom_extensions": [
            {
                "vendor_name": "COMMON",
                "data": json.dumps(
                    {
                        "ontology_namespace": "http://example.org/ontology/oprisk#",
                        "ontology_osi_file": "osi/oprisk_ontology_semantic_model.yaml",
                        "ontology_owl_turtle_file": "ontology/operational_risk_ontology.ttl",
                        "note": (
                            "Per-field semantic_uri values in each dataset field's "
                            "custom_extensions are CURIEs into the orisk: namespace "
                            "defined in the OWL ontology file above. OSI's Ontology "
                            "working group had not shipped a native ontology construct "
                            "as of spec v0.1.1, so ontology linkage is carried via "
                            "custom_extensions pending that construct."
                        ),
                    }
                ),
            }
        ],
    }
    document = {"version": "0.2.0.dev0", "semantic_model": [model]}

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w") as f:
        f.write(
            "# yaml-language-server: $schema=https://raw.githubusercontent.com/"
            "open-semantic-interchange/OSI/main/core-spec/osi-schema.json\n"
            "# =============================================================================\n"
            "# Operational Risk Scenario Analysis -- OSI / Apache Ossie Semantic Model\n"
            "# Conforms to Open Semantic Interchange core spec v0.1.1\n"
            "# https://github.com/open-semantic-interchange/OSI\n"
            "# Structure verified against examples/tpcds_semantic_model.yaml, the\n"
            "# project's own reference example, not just the abstract spec.yaml.\n"
            "# Generated by build_osi_model.py -- do not hand-edit datasets/fields;\n"
            "# edit schemas/*.yaml and re-run instead. METRICS is hand-authored below.\n"
            "# =============================================================================\n"
        )
        dumper = yaml.SafeDumper
        dumper.ignore_aliases = lambda self, data: True  # never emit &id001/*id001 anchors
        yaml.dump(document, f, Dumper=dumper, sort_keys=False, default_flow_style=False, width=100)
    print(f"wrote {OUT_PATH}")


if __name__ == "__main__":
    build()
