"""Offline retrieval diagnostic. Run python -m tests.evaluate_intake from backend."""

import csv
import json
import math
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from qdrant_client import QdrantClient

from app.agents.intake import knowledge
from app.services.vector import VectorStore

QUERIES = {
    "C001": "A pothole swallowed my front wheel",
    "C002": "पदपथावरची फरशी तुटली आहे",
    "C003": "मुख्य पाइप फट गया है",
    "C004": "nal me paani do din se nahi aaya",
    "C005": "Our water tastes like rust",
    "C006": "कचरा गाडी चार दिवस आली नाही",
    "C007": "खाली जगह पर लोग कूड़ा डालते हैं",
    "C008": "gatar ka paani sadak par beh raha hai",
    "C009": "Two streetlights have gone out",
    "C010": "खांबावरील तार उघडी आहे",
    "C011": "स्वास्थ्य केंद्र की छत टपक रही है",
    "C012": "public toilet me bahut gandagi hai",
    "C013": "My income certificate hasn't arrived",
    "C014": "माझ्या जमिनीच्या सातबाऱ्यावर नाव चुकीचे आहे",
    "C015": "ग्राम पंचायत का दफ्तर कभी नहीं खुलता",
    "C016": "park ke jhoole toot gaye hain",
    "C017": "A woman is being stalked on her commute",
    "C018": "लहान मुलाला काम करायला लावतात",
    "C019": "पेंशन योजना का आवेदन रुका हुआ है",
    "C020": "sarkari school ki deewar gir gayi",
    "C021": "The bus stop has no seating",
    "C022": "पिकावरील रोगासाठी कृषी मार्गदर्शन हवे",
    "C023": "नहर में गाद हटानी है",
    "C024": "gaay ke liye vet nahi mil raha",
    "C025": "The ration shop is short weighing grain",
    "C026": "बाजारात लोकांना धमकी दिली जात आहे",
    "C027": "तूफान से पूरी बस्ती डूब गई",
    "C028": "meri complaint galat department ko bheji",
    "C029": "Three prior reports of this civic problem are still unresolved",
    "C030": "मला गोपनीय उपचार मिळत नाहीत",
}


def evaluate():
    root = Path(__file__).resolve().parents[1]
    with (root.parent / "Database/datasets/grievance_category_master.csv").open(
        encoding="utf-8-sig"
    ) as stream:
        leaves = {
            row["category_id"]: dict(
                row, main_id=knowledge.HIERARCHY[row["category_id"]][0]
            )
            for row in csv.DictReader(stream)
        }
    assert leaves.keys() == QUERIES.keys()
    data = json.loads(
        (root / "seed/intake_rules.proposed.json").read_text(encoding="utf8")
    )
    data.update(leaves=leaves, examples={}, model="local-hash-384")
    scores = {}
    with closing(QdrantClient(":memory:")) as client:
        store = SimpleNamespace(
            get_client=lambda: client, point_id_for_case=VectorStore.point_id_for_case
        )
        with patch.object(knowledge, "get_vector_store", return_value=store):
            knowledge.build_index(data)
            for key, query in QUERIES.items():
                search = knowledge.Retrieval(data, [query])
                for level, keys, expected in [
                    (
                        "main",
                        sorted({r["main_id"] for r in leaves.values()}),
                        leaves[key]["main_id"],
                    ),
                    ("leaf", list(leaves), key),
                ]:
                    fused = search.rank(keys)
                    lexical, dense = search.history[-1]["channels"]
                    for mode, rank in [
                        ("BM25", lexical),
                        ("hash", dense),
                        ("hybrid", fused),
                    ]:
                        for k in (1, 5):
                            scores.setdefault((level, mode, k), []).append(
                                expected in rank[:k]
                            )
    for name, values in scores.items():
        n = len(values)
        p = sum(values) / n
        z = 1.96
        center = (p + z * z / (2 * n)) / (1 + z * z / n)
        delta = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        print(
            *name,
            sum(values),
            "/",
            n,
            f"Wilson 95% [{center - delta:.3f}, {center + delta:.3f}]",
        )


if __name__ == "__main__":
    evaluate()
