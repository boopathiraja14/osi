"""
Lightweight, dependency-minimal semantic search over:
  - osi/oprisk_semantic_model.yaml  (OSI/Apache Ossie datasets, fields, metrics)
  - osi/oprisk_ontology.yaml        (Ossie native ontology: concepts, relationships)
  - mcp_server/sql_templates/registry.yaml

Uses TF-IDF + cosine similarity (scikit-learn) rather than a downloaded
embedding model, so the server works fully offline once
`pip install -r requirements.txt` has run once from PyPI.
"""
from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSI_MODEL_PATH = os.path.join(BASE_DIR, "osi", "oprisk_semantic_model.yaml")
OSI_ONTOLOGY_PATH = os.path.join(BASE_DIR, "osi", "oprisk_ontology.yaml")
SQL_TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql_templates")


@dataclass
class SearchDocument:
    doc_id: str
    kind: str            # "dataset" | "field" | "metric" | "ontology_concept" | "sql_template"
    title: str
    text: str
    metadata: dict = field(default_factory=dict)


def _ai_context_text(ai_context) -> str:
    """ai_context in OSI is either a plain string or an object with
    instructions/synonyms/examples keys -- flatten either form to text."""
    if not ai_context:
        return ""
    if isinstance(ai_context, str):
        return ai_context
    parts = [ai_context.get("instructions", "")]
    parts += ai_context.get("synonyms", []) or []
    parts += ai_context.get("examples", []) or []
    return " ".join(p for p in parts if p)


def _load_semantic_model_documents() -> list[SearchDocument]:
    docs = []
    if not os.path.exists(OSI_MODEL_PATH):
        return docs
    with open(OSI_MODEL_PATH) as f:
        model = yaml.safe_load(f)["semantic_model"][0]

    for ds in model.get("datasets", []):
        field_text = " ".join(
            f"{fl.get('name','')} {fl.get('description','')} {_ai_context_text(fl.get('ai_context'))}"
            for fl in ds.get("fields", [])
        )
        text = " ".join(
            [
                ds["name"],
                ds.get("description", ""),
                _ai_context_text(ds.get("ai_context")),
                field_text,
            ]
        )
        docs.append(
            SearchDocument(
                doc_id=f"dataset:{ds['name']}",
                kind="dataset",
                title=ds["name"],
                text=text,
                metadata={"source": ds.get("source")},
            )
        )
        for fl in ds.get("fields", []):
            docs.append(
                SearchDocument(
                    doc_id=f"field:{ds['name']}.{fl['name']}",
                    kind="field",
                    title=f"{ds['name']}.{fl['name']}",
                    text=f"{fl['name']} {fl.get('description','')} {_ai_context_text(fl.get('ai_context'))}",
                    metadata={"dataset": ds["name"]},
                )
            )

    for metric in model.get("metrics", []):
        docs.append(
            SearchDocument(
                doc_id=f"metric:{metric['name']}",
                kind="metric",
                title=metric["name"],
                text=" ".join(
                    [
                        metric["name"],
                        metric.get("description", ""),
                        _ai_context_text(metric.get("ai_context")),
                    ]
                ),
                metadata={},
            )
        )
    return docs


def _load_ontology_documents() -> list[SearchDocument]:
    docs = []
    if not os.path.exists(OSI_ONTOLOGY_PATH):
        return docs
    with open(OSI_ONTOLOGY_PATH) as f:
        onto = yaml.safe_load(f)

    for component in onto.get("ontology", []):
        concept = component["concept"]
        rel_text = " ".join(
            " ".join(r.get("verbalizes", []) or []) for r in component.get("relationships", []) or []
        )
        text = " ".join(
            [
                concept["name"],
                concept.get("type", ""),
                concept.get("description", ""),
                rel_text,
            ]
        )
        docs.append(
            SearchDocument(
                doc_id=f"ontology_concept:{concept['name']}",
                kind="ontology_concept",
                title=concept["name"],
                text=text,
                metadata={"concept_type": concept.get("type")},
            )
        )
    return docs


def _load_sql_template_documents() -> list[SearchDocument]:
    reg_path = os.path.join(SQL_TEMPLATES_DIR, "registry.yaml")
    docs = []
    if not os.path.exists(reg_path):
        return docs
    with open(reg_path) as f:
        registry = yaml.safe_load(f)
    for tpl in registry.get("templates", []):
        text = " ".join(
            [tpl["name"], tpl.get("description", ""), " ".join(tpl.get("reads_tables", []) or [])]
        )
        docs.append(
            SearchDocument(
                doc_id=f"sql_template:{tpl['name']}",
                kind="sql_template",
                title=tpl["name"],
                text=text,
                metadata={"file": tpl["file"]},
            )
        )
    return docs


class SemanticIndex:
    """In-memory TF-IDF index, rebuilt on demand (cheap: <100 docs)."""

    def __init__(self):
        self.documents: list[SearchDocument] = []
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None
        self.rebuild()

    def rebuild(self) -> None:
        self.documents = (
            _load_semantic_model_documents()
            + _load_ontology_documents()
            + _load_sql_template_documents()
        )
        corpus = [d.text for d in self.documents]
        self._vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self._matrix = self._vectorizer.fit_transform(corpus) if corpus else None

    def search(self, query: str, top_k: int = 5, kind: str | None = None) -> list[dict]:
        if not self.documents or self._matrix is None:
            return []
        query_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self._matrix)[0]
        ranked = sorted(zip(self.documents, scores), key=lambda pair: pair[1], reverse=True)
        results = []
        for doc, score in ranked:
            if kind and doc.kind != kind:
                continue
            if score <= 0:
                continue
            results.append(
                {
                    "doc_id": doc.doc_id,
                    "kind": doc.kind,
                    "title": doc.title,
                    "score": round(float(score), 4),
                    "metadata": doc.metadata,
                }
            )
            if len(results) >= top_k:
                break
        return results


_INDEX: SemanticIndex | None = None


def get_index() -> SemanticIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = SemanticIndex()
    return _INDEX
