# Operational Risk Scenario Analysis — OSI / Apache Ossie Semantic Layer + MCP Server

Open-source semantic layer + MCP server for a standard bundle of operational
risk scenario analysis tables, conforming to the **Open Semantic Interchange
(OSI)** specification — now hosted at the Apache Software Foundation as
**Apache Ossie** (`github.com/open-semantic-interchange/OSI`, soon
`apache/ossie`).

## Conformance — actually verified, not assumed

I cloned the real upstream repo and ran its own validator against every YAML
file here:

```
$ python validation/validate.py osi/oprisk_semantic_model.yaml
Validation PASSED: oprisk_semantic_model.yaml

$ python validation/validate.py osi/oprisk_ontology.yaml --schema ontology/ontology.json
Validation PASSED: oprisk_ontology.yaml
```

Two corrections worth flagging, since they came from things a static read of
the abstract spec doc would have gotten wrong:

1. **`semantic_model` is a list, and `ai_context` is an object**, not a
   string — the abstract `core-spec/spec.yaml` renders ambiguously through
   documentation tooling and looks like `ai_context: string`. The actual
   shipped reference example (`examples/tpcds_semantic_model.yaml`) shows
   `semantic_model:` as a YAML list with one entry, and `ai_context` as
   `{instructions: "..."}` at the model level or `{synonyms: [...]}` at
   dataset/field/metric level. I matched the real example, not the doc prose.
2. **Spec version is `0.2.0.dev0`**, not `0.1.1`. A web search initially
   surfaced a stale cached page quoting `0.1.1`; the live repo's schema
   `const` requires `0.2.0.dev0`. Fixed and re-validated.

## What's in here

```
oprisk-mcp/
├── osi/                                   # the actual OSI/Ossie-conformant deliverable
│   ├── oprisk_semantic_model.yaml         # OSI core spec: datasets, fields, relationships, metrics
│   └── oprisk_ontology.yaml               # Ossie native Ontology spec: concepts, relationships, mappings
├── schemas/                                # source input (see "Build pipeline" below)
│   └── *.yaml                              # one file per table, hand-edited
├── build_osi_model.py                      # schemas/*.yaml -> osi/oprisk_semantic_model.yaml
├── build_osi_ontology.py                   # hand-authored -> osi/oprisk_ontology.yaml
├── mcp_server/
│   ├── server.py                # FastMCP server: resources + tools, reads osi/*.yaml directly
│   ├── semantic_search.py       # TF-IDF search over datasets/fields/metrics/ontology/SQL templates
│   ├── seed_db.py                # builds data/oprisk.duckdb from osi/oprisk_semantic_model.yaml + sample rows
│   ├── requirements.txt
│   └── sql_templates/
│       ├── registry.yaml         # detailed metadata for a SQL agent (params, output columns, safety notes)
│       ├── expected_loss_by_scenario.sql
│       ├── top_scenarios_by_capital_contribution.sql
│       ├── control_gap_analysis.sql
│       ├── loss_event_trend.sql
│       ├── kri_breach_summary.sql
│       ├── scenario_backtest_vs_actuals.sql
│       ├── external_benchmark_comparison.sql
│       └── scenario_full_profile.sql
└── data/                          # created by seed_db.py (gitignore this)
```

### Build pipeline

`schemas/*.yaml` is a simpler, flat per-table format I use as hand-editable
source — think of it like dbt model source files. `build_osi_model.py`
compiles it into the actual OSI-conformant `osi/oprisk_semantic_model.yaml`
artifact (datasets, fields with multi-dialect expressions, relationships
inferred from `foreign_keys`, plus 7 hand-authored cross-dataset metrics).
**`osi/oprisk_semantic_model.yaml` is the file that's actually the
standard-conformant deliverable and the one the MCP server reads at
runtime** — `schemas/*.yaml` is upstream source, not itself OSI-conformant.

If you'd rather hand-edit the OSI YAML directly instead of going through
`schemas/`, that's fine too — just keep it passing `validate.py`.

### The two OSI YAML files, and why there are two

- **`osi/oprisk_semantic_model.yaml`** (OSI core spec): the physical/logical
  layer — 10 datasets (tables), their fields, FK relationships, and 7
  model-level metrics (expected annual loss, capital contribution, KRI
  breach count, etc.).
- **`osi/oprisk_ontology.yaml`** (Ossie's native Ontology spec — a
  fact-oriented/ORM-style model, *not* OWL/RDF): the conceptual layer —
  `RiskScenario`, `EventTypeCategory`, `BusinessLineCategory`, `Control`,
  `ScenarioAssessment`, `LossDistributionParameters`, `LossEvent`,
  `ExternalLossEvent`, `KeyRiskIndicator`, `RiskRegisterEntry` as concepts,
  with relationships (`has_event_type`, `mitigates`, `assesses`, `monitors`,
  `registers`, etc.), multiplicities, and natural-language verbalizations —
  independent of any one tool's physical schema. It also includes a
  `derived_by` example (`ScenarioInAppetiteBreach`, a subtype of
  `RiskScenario` derived from a risk-register appetite breach) and an
  `ontology_mappings` section showing how dataset fields populate ontology
  concepts/links, per the `ObjectMapping`/`LinkMapping` pattern in
  `ontology/ontology.md`.

This wasn't in my first pass — I initially built a custom OWL/Turtle
ontology because I assumed OSI didn't have a native ontology construct yet.
It does; I found it in the live repo (`ontology/ontology.json`,
`ontology/ontology.md`) and rebuilt against it.

## Assumptions I'm still making (please correct if wrong)

**The "bundle of tables"** wasn't specified in the original request, so I
used the 10 tables a Basel-aligned op-risk scenario analysis program
typically runs on: event type taxonomy, business line taxonomy, scenario
inventory, scenario assessment (workshop output), control assessment (RCSA),
loss distribution parameters (LDA/Monte Carlo inputs), internal loss events,
external loss reference (ORX-style), KRIs, and the risk register.

## Running it

```bash
cd mcp_server
pip install -r requirements.txt
python seed_db.py       # one-time: builds data/oprisk.duckdb with sample rows
python server.py        # starts the MCP server over stdio
```

To use it from Claude Desktop / Claude Code, add to your MCP config:

```json
{
  "mcpServers": {
    "oprisk-scenario-analysis": {
      "command": "python",
      "args": ["/absolute/path/to/oprisk-mcp/mcp_server/server.py"]
    }
  }
}
```

## What the server exposes

**Resources**:
- `osi-dataset://{dataset_name}` — one dataset's YAML from the semantic model
- `osi-semantic-model://full` — the entire semantic model file
- `osi-ontology://full` — the entire ontology file
- `osi-ontology-concept://{name}` — one ontology concept + its relationships
- `sql-template://{template_name}` — raw SQL text for one template
- `sql-template-registry://all` — full template metadata registry

**Tools**:
- `list_tables()` / `get_table_schema(table_name)` — OSI dataset discovery
- `list_metrics()` / `get_metric(metric_name)` — OSI model-level metrics
- `list_ontology_concepts()` / `get_ontology_concept(name)` — ontology discovery
- `semantic_search(query, top_k, kind)` — TF-IDF search across datasets,
  fields, metrics, ontology concepts, and SQL templates
- `list_sql_templates()` / `get_sql_template(name)` — SQL agent discovery
- `run_sql_template(name, params)` — execute a named template with bound
  parameters (safe: parameters are bound through DuckDB's parameterized
  `execute()`, never string-interpolated)
- `run_sql(query, params)` — ad-hoc query, restricted to `SELECT`/`WITH`,
  connection opened read-only, statement-stacking blocked, as defense in
  depth on top of parameter binding

## Why the SQL agent layer is designed this way

- **No string-built SQL.** Every template uses DuckDB named parameters
  (`$param_name`). An agent fills a `params` dict; the server binds it.
- **Optional filters use the `($param IS NULL OR col = $param)` pattern**
  throughout, so an agent can omit a filter by passing `None`.
- **`registry.yaml` is written for an LLM to read before it writes SQL** —
  each template documents which questions it answers, which tables it
  touches, and its exact parameter/output contract.
- **`run_sql` stays available** for genuinely ad-hoc questions, locked to
  read-only `SELECT`/`WITH` with no multi-statement execution.

## Extending

- **New table**: add a `schemas/*.yaml` file (same shape as the existing
  ones), re-run `python build_osi_model.py`, and `seed_db.py` will pick up
  the new dataset automatically (DDL is generated from each field's
  `custom_extensions.sql_type`).
- **New ontology concept**: add it to the `ONTOLOGY` list in
  `build_osi_ontology.py` and re-run.
- **New SQL template**: add a `.sql` file with `$named` parameters plus an
  entry in `sql_templates/registry.yaml`.
- **Real embeddings instead of TF-IDF**: swap the vectorizer in
  `semantic_search.py`; the indexing/query interface is unchanged.
- **Re-validate anytime**: clone `github.com/open-semantic-interchange/OSI`
  and run `python validation/validate.py <file> [--schema ontology/ontology.json]`.
