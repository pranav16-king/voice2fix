"""Opt-in live evaluation of authored queries. No citizen records or routing."""

import argparse
import csv
import json
import logging
import os
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from qdrant_client import QdrantClient

from app.agents.intake import classifier as ai
from app.agents.intake import knowledge
from app.services.vector import VectorStore
from tests.evaluate_intake import QUERIES


def benchmark(keys):
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "seed/intake_rules.proposed.json").read_text("utf8"))
    leaves = {}
    with (root.parent / "Database/datasets/grievance_category_master.csv").open(
        encoding="utf-8-sig"
    ) as stream:
        for row in csv.DictReader(stream):
            key = row["category_id"]
            for field in ("sensitive", "identity_hiding", "auto_resolution_allowed"):
                row[field] = row[field].upper() == "TRUE"
            row["main_id"] = knowledge.HIERARCHY[key][0]
            leaves[key] = row
    data.update(leaves=leaves, examples={}, model="local-hash-384")
    failures = 0
    with closing(QdrantClient(":memory:")) as client:
        store = SimpleNamespace(
            get_client=lambda: client, point_id_for_case=VectorStore.point_id_for_case
        )
        with patch.object(knowledge, "get_vector_store", return_value=store):
            knowledge.build_index(data)
            for key in keys:
                session = ai.Session()
                query = QUERIES[key]
                report = {"expected": key, "status": "ABSTAIN"}
                try:
                    rewrite = ai.correct(session, query)
                    report.update(
                        language=rewrite["language"], rewrite=rewrite["rewrite_status"]
                    )
                    split = ai.extract(session, query, rewrite)
                    if split.danger:
                        report["status"] = "PROTECTED_REVIEW"
                    elif split.intent == "NEW_GRIEVANCE" and len(split.spans) == 1:
                        result = ai.classify(
                            session,
                            data,
                            query,
                            rewrite["cleaned_query"],
                            lambda _: None,
                        )
                        report.update(
                            status=result["status"], selected=result.get("category_id")
                        )
                    failures = 0
                except ai.Unavailable:
                    failures += 1
                    report["status"] = "UNAVAILABLE"
                report.update(
                    ms=round(1000 * (time.monotonic() - session.started)),
                    calls=session.metrics["calls"],
                )
                print(json.dumps(report), flush=True)
                if failures >= 2:
                    break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", nargs="+", choices=list(QUERIES), required=True)
    args = parser.parse_args()
    os.environ.update(
        LANGFUSE_PUBLIC_KEY="", LANGFUSE_SECRET_KEY="", LANGFUSE_TRACING_ENABLED="false"
    )
    logging.disable(logging.CRITICAL)
    benchmark(args.keys)
