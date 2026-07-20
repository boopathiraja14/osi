"""
Operational Risk Scenario Analysis MCP Server (OSI / Apache Ossie-conformant)
==============================================================================

Serves the semantic layer from two OSI/Apache Ossie-conformant YAML files
(validated against the real upstream schema/validator -- see
build_osi_model.py and build_osi_ontology.py for provenance):

  osi/oprisk_semantic_model.yaml  -- OSI core spec: datasets, fields, metrics
  osi/oprisk_ontology.yaml        -- Ossie native Ontology spec: concepts,
                                      relationships, ontology_mappings

Resources
---------
  osi-dataset://{dataset_name}     -> one dataset's YAML from the semantic model
  osi-semantic-model://full        -> the entire semantic model file
  osi-ontology://full              -> the entire ontology file
  osi-ontology-concept://{name}    -> one ontology concept + its relationships
  sql-template://{template_name}   -> raw SQL text for one named template
  sql-template-registry://all      -> the full SQL template registry YAML

Tools
-----
  list_tables() / get_table_schema(table_name)   -- OSI dataset discovery
  list_metrics() / get_metric(metric_name)        -- OSI metric discovery
  list_ontology_concepts() / get_ontology_concept(name)
  semantic_search(query, top_k, kind)             -- TF-IDF over datasets/fields/metrics/concepts/SQL templates
  list_sql_templates() / get_sql_template(name)
  run_sql_template(name, params)                  -- safe, parameter-bound
  run_sql(query, params)                          -- ad-hoc, SELECT-only, parameter-bound

Run:
  pip install -r requirements.txt
  python seed_db.py          # one-time: builds data/oprisk.duckdb with sample rows
  python server.py           # starts the MCP server over stdio
"""
from __future__ import annotations

import os
import re

import duckdb
import yaml
from mcp.server.fastmcp import FastMCP

from semantic_search import get_index

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSI_MODEL_PATH = os.path.join(BASE_DIR, "osi", "oprisk_semantic_model.yaml")
OSI_ONTOLOGY_PATH = os.path.join(BASE_DIR, "osi", "oprisk_ontology.yaml")
SQL_TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql_templates")
DB_PATH = os.path.join(BASE_DIR, "data", "oprisk.duckdb")

mcp = FastMCP("oprisk-scenario-analysis")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _load_yaml(path: str) -> dict:
    with open(path, "r") as f:
        return yaml.safe_load(f)


def _semantic_model() -> dict:
    return _load_yaml(OSI_MODEL_PATH)["semantic_model"][0]


def _ontology() -> dict:
    return _load_yaml(OSI_ONTOLOGY_PATH)


def _dataset(table_name: str) -> dict:
    for ds in _semantic_model()["datasets"]:
        if ds["name"] == table_name:
            return ds
    raise ValueError(f"Unknown dataset/table '{table_name}'")


def _metric(metric_name: str) -> dict:
    for m in _semantic_model()["metrics"]:
        if m["name"] == metric_name:
            return m
    raise ValueError(f"Unknown metric '{metric_name}'")


def _ontology_component(concept_name: str) -> dict:
    for component in _ontology()["ontology"]:
        if component["concept"]["name"] == concept_name:
            return component
    raise ValueError(f"Unknown ontology concept '{concept_name}'")


def _template_meta(template_name: str) -> dict:
    registry = _load_yaml(os.path.join(SQL_TEMPLATES_DIR, "registry.yaml"))
    for tpl in registry["templates"]:
        if tpl["name"] == template_name:
            return tpl
    raise ValueError(f"Unknown SQL template '{template_name}'")


def _db_connection() -> duckdb.DuckDBPyConnection:
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(
            "Database not found. Run `python seed_db.py` first to build data/oprisk.duckdb."
        )
    return duckdb.connect(DB_PATH, read_only=True)


_SELECT_ONLY_RE = re.compile(r"^\s*(WITH|SELECT)\b", re.IGNORECASE | re.DOTALL)


def _assert_select_only(sql_text: str) -> None:
    """Defense in depth: even though the DuckDB connection is opened
    read_only=True, also reject anything that isn't a SELECT/WITH statement
    and block statement-separator injection via semicolon stacking."""
    if not _SELECT_ONLY_RE.match(sql_text):
        raise ValueError("Only SELECT/WITH (read-only) queries are permitted.")
    stripped = sql_text.strip().rstrip(";")
    if ";" in stripped:
        raise ValueError("Multiple statements are not permitted.")


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------
@mcp.resource("osi-dataset://{dataset_name}")
def get_dataset_resource(dataset_name: str) -> str:
    """One dataset's YAML (OSI core spec Dataset shape) from the semantic model."""
    return yaml.safe_dump(_dataset(dataset_name), sort_keys=False)


@mcp.resource("osi-semantic-model://full")
def get_semantic_model_resource() -> str:
    """The entire OSI-conformant semantic model file."""
    with open(OSI_MODEL_PATH, "r") as f:
        return f.read()


@mcp.resource("osi-ontology://full")
def get_ontology_resource() -> str:
    """The entire Ossie-native ontology file (concepts, relationships, ontology_mappings)."""
    with open(OSI_ONTOLOGY_PATH, "r") as f:
        return f.read()


@mcp.resource("osi-ontology-concept://{concept_name}")
def get_ontology_concept_resource(concept_name: str) -> str:
    """One ontology concept plus the relationships declared under it."""
    return yaml.safe_dump(_ontology_component(concept_name), sort_keys=False)


@mcp.resource("sql-template://{template_name}")
def get_sql_template_resource(template_name: str) -> str:
    """Raw parameterized SQL text for one named template."""
    meta = _template_meta(template_name)
    with open(os.path.join(SQL_TEMPLATES_DIR, meta["file"]), "r") as f:
        return f.read()


@mcp.resource("sql-template-registry://all")
def get_sql_template_registry_resource() -> str:
    """Full SQL template registry (names, params, output columns)."""
    with open(os.path.join(SQL_TEMPLATES_DIR, "registry.yaml"), "r") as f:
        return f.read()


# ---------------------------------------------------------------------------
# Tools: OSI semantic model discovery
# ---------------------------------------------------------------------------
@mcp.tool()
def list_tables() -> list[dict]:
    """List every dataset (table) in the OSI semantic model, with its
    description and AI-context instructions/synonyms."""
    out = []
    for ds in _semantic_model()["datasets"]:
        out.append(
            {
                "table": ds["name"],
                "source": ds.get("source"),
                "description": ds.get("description", "").strip(),
                "ai_context": ds.get("ai_context"),
            }
        )
    return out


@mcp.tool()
def get_table_schema(table_name: str) -> dict:
    """Return the full OSI dataset definition (fields, primary_key,
    unique_keys, custom_extensions) for one table."""
    return _dataset(table_name)


@mcp.tool()
def list_metrics() -> list[dict]:
    """List every model-level metric defined in the OSI semantic model
    (cross-dataset aggregate calculations)."""
    return [
        {"name": m["name"], "description": m.get("description", "").strip(), "ai_context": m.get("ai_context")}
        for m in _semantic_model()["metrics"]
    ]


@mcp.tool()
def get_metric(metric_name: str) -> dict:
    """Return the full metric definition, including its SQL expression(s)
    by dialect."""
    return _metric(metric_name)


@mcp.tool()
def list_ontology_concepts() -> list[dict]:
    """List concepts in the operational risk ontology (Ossie native
    Ontology spec), with type (EntityType/ValueType) and description."""
    out = []
    for component in _ontology()["ontology"]:
        c = component["concept"]
        out.append({"name": c["name"], "type": c.get("type"), "description": c.get("description", "")})
    return out


@mcp.tool()
def get_ontology_concept(concept_name: str) -> dict:
    """Return one ontology concept plus every relationship declared under
    it (roles, multiplicity, verbalization)."""
    return _ontology_component(concept_name)


# ---------------------------------------------------------------------------
# Tool: semantic search
# ---------------------------------------------------------------------------
@mcp.tool()
def semantic_search(query: str, top_k: int = 5, kind: str | None = None) -> list[dict]:
    """Semantic search across OSI datasets/fields/metrics, ontology
    concepts, and SQL templates. Use this first when you don't know which
    table/concept/template a question maps to.

    Args:
        query: natural-language search text, e.g. "control effectiveness testing".
        top_k: max number of results to return.
        kind: optional filter -- one of 'dataset', 'field', 'metric',
            'ontology_concept', 'sql_template'.
    """
    return get_index().search(query, top_k=top_k, kind=kind)


# ---------------------------------------------------------------------------
# Tools: SQL agent support
# ---------------------------------------------------------------------------
@mcp.tool()
def list_sql_templates() -> list[dict]:
    """List all available parameterized SQL templates with descriptions and
    the tables each one reads -- use this to pick a template before writing
    raw SQL."""
    registry = _load_yaml(os.path.join(SQL_TEMPLATES_DIR, "registry.yaml"))
    return [
        {
            "name": tpl["name"],
            "description": tpl["description"].strip(),
            "reads_tables": tpl["reads_tables"],
            "parameters": tpl["parameters"],
        }
        for tpl in registry["templates"]
    ]


@mcp.tool()
def get_sql_template(template_name: str) -> dict:
    """Return full metadata (parameters, output columns) plus the raw SQL
    text for one named template."""
    meta = _template_meta(template_name)
    with open(os.path.join(SQL_TEMPLATES_DIR, meta["file"]), "r") as f:
        sql_text = f.read()
    return {**meta, "sql_text": sql_text}


@mcp.tool()
def run_sql_template(template_name: str, params: dict) -> list[dict]:
    """Execute a named SQL template against the operational risk database
    with the given named parameters bound safely (no string interpolation).

    Args:
        template_name: one of the names returned by list_sql_templates().
        params: dict of parameter name -> value. Any parameter documented as
            optional/nullable can be passed as None to mean "no filter".
    """
    meta = _template_meta(template_name)
    with open(os.path.join(SQL_TEMPLATES_DIR, meta["file"]), "r") as f:
        sql_text = f.read()

    required = {p["name"] for p in meta["parameters"] if p.get("required")}
    missing = required - set(params or {})
    if missing:
        raise ValueError(f"Missing required parameters for '{template_name}': {sorted(missing)}")
    for p in meta["parameters"]:
        params.setdefault(p["name"], p.get("default"))

    con = _db_connection()
    try:
        result = con.execute(sql_text, params).fetchall()
        columns = [d[0] for d in con.description]
        return [dict(zip(columns, row)) for row in result]
    finally:
        con.close()


@mcp.tool()
def run_sql(query: str, params: dict | None = None) -> list[dict]:
    """Execute an ad-hoc, read-only SELECT query against the operational
    risk database. Only SELECT/WITH statements are permitted; the
    connection itself is opened read-only as defense in depth. Prefer named
    parameters (e.g. $min_date) bound via `params` over inline literals.

    Args:
        query: a single SELECT or WITH...SELECT statement. Use $name for
            any bind parameters.
        params: dict of parameter name -> value referenced in the query.
    """
    _assert_select_only(query)
    con = _db_connection()
    try:
        result = con.execute(query, params or {}).fetchall()
        columns = [d[0] for d in con.description]
        return [dict(zip(columns, row)) for row in result]
    finally:
        con.close()


if __name__ == "__main__":
    mcp.run()
