"""
Builds osi/oprisk_ontology.yaml conforming to Apache Ossie's native Ontology
specification (ontology/ontology.json in the upstream repo, spec v0.2.0.dev0)
-- a fact-oriented (ORM/NIAM-style) ontology model, NOT OWL/RDF.

Verified against the real upstream schema and validator, cloned from
https://github.com/open-semantic-interchange/OSI (Apache Ossie).

Concepts and relationships here mirror the same 10 tables in
oprisk_semantic_model.yaml, but expressed as ontology concepts/relationships
rather than dataset/field pairs -- e.g. "RiskScenario has_event_type
EventTypeCategory" instead of "scenario_inventory.event_type_id".

ontology_mappings ties the two together: it embeds a (trimmed) semantic
model and shows how its dataset fields populate ontology concepts/links,
per the ObjectMapping / LinkMapping pattern in ontology.md.

Run: python build_osi_ontology.py
Output: osi/oprisk_ontology.yaml
"""
import os

import yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(BASE_DIR, "osi", "oprisk_ontology.yaml")


def value_type(name, extends, requires=None, description=None):
    c = {"name": name, "type": "ValueType", "extends": extends}
    if description:
        c["description"] = description
    if requires:
        c["requires"] = requires
    return {"concept": c}


def id_relationship(id_value_type, concept_label):
    return {
        "name": "id",
        "roles": [{"concept": id_value_type}],
        "multiplicity": "OneToOne",
        "verbalizes": [f"{{{concept_label}}} is identified by {{{id_value_type}}}"],
    }


ONTOLOGY = [
    # -- Value types --------------------------------------------------------
    value_type("ScenarioId", ["String"], description="Unique scenario identifier, e.g. SCN-2026-014."),
    value_type("EventTypeId", ["String"], description="Basel event type identifier."),
    value_type("BusinessLineId", ["String"], description="Basel business line identifier."),
    value_type("AssessmentId", ["String"]),
    value_type("ControlId", ["String"]),
    value_type("ParamId", ["String"]),
    value_type("LossEventId", ["String"]),
    value_type("ExternalEventId", ["String"]),
    value_type("KriId", ["String"]),
    value_type("RegisterId", ["String"]),
    value_type(
        "Money",
        ["Decimal"],
        requires=["Money >= 0"],
        description="A non-negative monetary amount in a scenario's stated currency.",
    ),
    value_type(
        "AnnualFrequency",
        ["Decimal"],
        requires=["AnnualFrequency >= 0"],
        description="Expected number of occurrences per year.",
    ),
    value_type(
        "RiskLens",
        ["String"],
        requires=["RiskLens IN ('inherent', 'residual')"],
        description="Whether an estimate assumes no controls (inherent) or current controls (residual).",
    ),
    value_type(
        "AppetiteStatus",
        ["String"],
        requires=["AppetiteStatus IN ('within_appetite', 'near_limit', 'breach')"],
        description="Whether residual risk sits within board-approved risk appetite.",
    ),
    # -- Entity types ---------------------------------------------------------
    {
        "concept": {
            "name": "EventTypeCategory",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "Basel Level 1/2 operational risk event type classification.",
        },
        "relationships": [id_relationship("EventTypeId", "EventTypeCategory")],
    },
    {
        "concept": {
            "name": "BusinessLineCategory",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "Basel standardized business line classification.",
        },
        "relationships": [id_relationship("BusinessLineId", "BusinessLineCategory")],
    },
    {
        "concept": {
            "name": "RiskScenario",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "A plausible-but-severe tail event identified for scenario analysis.",
        },
        "relationships": [
            id_relationship("ScenarioId", "RiskScenario"),
            {
                "name": "has_event_type",
                "roles": [{"concept": "EventTypeCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{RiskScenario} has event type {EventTypeCategory}"],
            },
            {
                "name": "has_business_line",
                "roles": [{"concept": "BusinessLineCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{RiskScenario} has business line {BusinessLineCategory}"],
            },
        ],
    },
    {
        "concept": {
            "name": "ScenarioAssessment",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "Expert-judgment frequency/severity estimate for a scenario at a point in time.",
        },
        "relationships": [
            id_relationship("AssessmentId", "ScenarioAssessment"),
            {
                "name": "assesses",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ScenarioAssessment} assesses {RiskScenario}"],
            },
            {
                "name": "has_risk_lens",
                "roles": [{"concept": "RiskLens"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ScenarioAssessment} has risk lens {RiskLens}"],
            },
            {
                "name": "estimates_frequency",
                "roles": [{"concept": "AnnualFrequency"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ScenarioAssessment} estimates frequency {AnnualFrequency}"],
            },
            {
                "name": "estimates_max_severity",
                "roles": [{"concept": "Money"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ScenarioAssessment} estimates max severity {Money}"],
            },
        ],
    },
    {
        "concept": {
            "name": "Control",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "A preventive, detective, or corrective control mitigating a risk scenario.",
        },
        "relationships": [
            id_relationship("ControlId", "Control"),
            {
                "name": "mitigates",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{Control} mitigates {RiskScenario}"],
            },
        ],
    },
    {
        "concept": {
            "name": "LossDistributionParameters",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "Fitted frequency/severity distribution parameters for LDA/Monte Carlo modeling.",
        },
        "relationships": [
            id_relationship("ParamId", "LossDistributionParameters"),
            {
                "name": "parameterizes",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{LossDistributionParameters} parameterizes {RiskScenario}"],
            },
        ],
    },
    {
        "concept": {
            "name": "LossEvent",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "An actual realized internal operational risk loss event.",
        },
        "relationships": [
            id_relationship("LossEventId", "LossEvent"),
            {
                "name": "classified_as",
                "roles": [{"concept": "EventTypeCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{LossEvent} is classified as {EventTypeCategory}"],
            },
            {
                "name": "occurred_in",
                "roles": [{"concept": "BusinessLineCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{LossEvent} occurred in {BusinessLineCategory}"],
            },
            {
                "name": "relates_to",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{LossEvent} relates to {RiskScenario}"],
            },
        ],
    },
    {
        "concept": {
            "name": "ExternalLossEvent",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "A loss event sourced from external/consortium data used for benchmarking.",
        },
        "relationships": [
            id_relationship("ExternalEventId", "ExternalLossEvent"),
            {
                "name": "classified_as",
                "roles": [{"concept": "EventTypeCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ExternalLossEvent} is classified as {EventTypeCategory}"],
            },
            {
                "name": "occurred_in",
                "roles": [{"concept": "BusinessLineCategory"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{ExternalLossEvent} occurred in {BusinessLineCategory}"],
            },
        ],
    },
    {
        "concept": {
            "name": "KeyRiskIndicator",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "An early-warning metric tracked over time and linked to a scenario.",
        },
        "relationships": [
            id_relationship("KriId", "KeyRiskIndicator"),
            {
                "name": "monitors",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{KeyRiskIndicator} monitors {RiskScenario}"],
            },
        ],
    },
    {
        "concept": {
            "name": "RiskRegisterEntry",
            "type": "EntityType",
            "identify_by": ["id"],
            "description": "Aggregated, committee-facing view of risk rating, capital impact, and appetite status.",
        },
        "relationships": [
            id_relationship("RegisterId", "RiskRegisterEntry"),
            {
                "name": "registers",
                "roles": [{"concept": "RiskScenario"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{RiskRegisterEntry} registers {RiskScenario}"],
            },
            {
                "name": "has_appetite_status",
                "roles": [{"concept": "AppetiteStatus"}],
                "multiplicity": "ManyToOne",
                "verbalizes": ["{RiskRegisterEntry} has appetite status {AppetiteStatus}"],
            },
        ],
    },
    # -- Derived concept, illustrating derived_by ----------------------------
    {
        "concept": {
            "name": "ScenarioInAppetiteBreach",
            "type": "EntityType",
            "extends": ["RiskScenario"],
            "description": (
                "Subtype of RiskScenario whose current risk register entry shows "
                "an appetite breach -- derived from RiskRegisterEntry.registers and "
                "RiskRegisterEntry.has_appetite_status."
            ),
            "derived_by": [
                "EXISTS ( RiskRegisterEntry.registers(RiskScenario) AND "
                "RiskRegisterEntry.has_appetite_status = 'breach' )"
            ],
        }
    },
]


def build_ontology_mappings():
    """A trimmed, illustrative mapping from a subset of the semantic model's
    datasets/fields to ontology concepts/relationships, per the
    ObjectMapping/LinkMapping pattern in ontology.md. Full production mapping
    would cover every concept above; this demonstrates the pattern for the
    core RiskScenario -> EventTypeCategory / BusinessLineCategory links so
    it is directly extensible to the remaining concepts."""
    semantic_model = {
        "name": "operational_risk_scenario_analysis_subset",
        "description": "Trimmed subset of oprisk_semantic_model.yaml used to illustrate ontology mapping.",
        "datasets": [
            {
                "name": "event_type_taxonomy",
                "source": "oprisk.event_type_taxonomy",
                "primary_key": ["event_type_id"],
                "fields": [
                    {
                        "name": "event_type_id",
                        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "event_type_id"}]},
                    }
                ],
            },
            {
                "name": "business_line_taxonomy",
                "source": "oprisk.business_line_taxonomy",
                "primary_key": ["business_line_id"],
                "fields": [
                    {
                        "name": "business_line_id",
                        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "business_line_id"}]},
                    }
                ],
            },
            {
                "name": "scenario_inventory",
                "source": "oprisk.scenario_inventory",
                "primary_key": ["scenario_id"],
                "fields": [
                    {
                        "name": "scenario_id",
                        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "scenario_id"}]},
                    },
                    {
                        "name": "event_type_id",
                        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "event_type_id"}]},
                    },
                    {
                        "name": "business_line_id",
                        "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "business_line_id"}]},
                    },
                ],
            },
        ],
        "relationships": [
            {
                "name": "scenario_inventory__event_type_id__to__event_type_taxonomy",
                "from": "scenario_inventory",
                "to": "event_type_taxonomy",
                "from_columns": ["event_type_id"],
                "to_columns": ["event_type_id"],
            },
            {
                "name": "scenario_inventory__business_line_id__to__business_line_taxonomy",
                "from": "scenario_inventory",
                "to": "business_line_taxonomy",
                "from_columns": ["business_line_id"],
                "to_columns": ["business_line_id"],
            },
        ],
    }

    concept_mappings = [
        {
            "concept": "EventTypeCategory",
            "object_mappings": [{"expression": "event_type_taxonomy.event_type_id"}],
        },
        {
            "concept": "BusinessLineCategory",
            "object_mappings": [{"expression": "business_line_taxonomy.business_line_id"}],
        },
        {
            "concept": "RiskScenario",
            "object_mappings": [{"expression": "scenario_inventory.scenario_id"}],
            "link_mappings": [
                {
                    "object_mapping": {"expression": "scenario_inventory.scenario_id"},
                    "relationship": "has_event_type",
                    "children": [
                        {
                            "object_mapping": {"concept": "EventTypeCategory", "expression": "scenario_inventory.event_type_id"},
                        }
                    ],
                },
                {
                    "object_mapping": {"expression": "scenario_inventory.scenario_id"},
                    "relationship": "has_business_line",
                    "children": [
                        {
                            "object_mapping": {"concept": "BusinessLineCategory", "expression": "scenario_inventory.business_line_id"},
                        }
                    ],
                },
            ],
        },
    ]

    return [
        {
            "name": "oprisk_semantic_model_to_ontology",
            "description": (
                "Illustrative mapping from the operational risk semantic model "
                "(subset) to the operational risk ontology concepts/relationships."
            ),
            "semantic_model": semantic_model,
            "concept_mappings": concept_mappings,
        }
    ]


def build():
    document = {
        "version": "0.2.0.dev0",
        "name": "operational_risk_ontology",
        "description": (
            "Fact-oriented ontology for operational risk scenario analysis: "
            "concepts (RiskScenario, EventTypeCategory, BusinessLineCategory, "
            "Control, ScenarioAssessment, LossDistributionParameters, LossEvent, "
            "ExternalLossEvent, KeyRiskIndicator, RiskRegisterEntry) and the "
            "relationships between them, expressed per Apache Ossie's native "
            "Ontology specification."
        ),
        "ai_context": {
            "instructions": (
                "Use this ontology to reason about operational risk scenario "
                "analysis concepts independent of any single tool's physical "
                "schema. RiskScenario is the central concept: it has an event "
                "type and business line, is assessed by ScenarioAssessment "
                "records, mitigated by Control records, parameterized by "
                "LossDistributionParameters, related to actual LossEvent "
                "records, monitored by KeyRiskIndicator records, and "
                "registered in a RiskRegisterEntry that carries the current "
                "capital and appetite status."
            )
        },
        "ontology": ONTOLOGY,
        "ontology_mappings": build_ontology_mappings(),
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w") as f:
        f.write(
            "# yaml-language-server: $schema=https://raw.githubusercontent.com/"
            "open-semantic-interchange/OSI/main/ontology/ontology.json\n"
            "# =============================================================================\n"
            "# Operational Risk Ontology -- Apache Ossie native Ontology specification\n"
            "# Conforms to Ossie ontology spec v0.2.0.dev0 (ontology/ontology.json)\n"
            "# https://github.com/open-semantic-interchange/OSI/blob/main/ontology/ontology.md\n"
            "# This is a fact-oriented (ORM/NIAM-style) ontology: concepts + the\n"
            "# relationships where each plays the first role, NOT OWL/RDF. It complements\n"
            "# (does not replace) osi/oprisk_semantic_model.yaml, and links to it via\n"
            "# ontology_mappings below.\n"
            "# Generated by build_osi_ontology.py.\n"
            "# =============================================================================\n"
        )
        dumper = yaml.SafeDumper
        dumper.ignore_aliases = lambda self, data: True
        yaml.dump(document, f, Dumper=dumper, sort_keys=False, default_flow_style=False, width=100)
    print(f"wrote {OUT_PATH}")


if __name__ == "__main__":
    build()
