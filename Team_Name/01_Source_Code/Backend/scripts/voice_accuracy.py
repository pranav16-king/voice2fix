"""Offline evaluation of consented, human-labelled, paired transcripts.

Reads JSONL locally, writes only aggregates to stdout. Never opens an audio file.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import unicodedata

FIELDS = ("place", "ward", "category", "numbers")
LANGUAGES = ("mr", "hi", "en", "mixed")
GOALS = {"mr": .12, "hi": .08, "en": .08}


def normalize(text):
    text = unicodedata.normalize("NFC", str(text)).casefold()
    return " ".join("".join(
        str(unicodedata.decimal(c)) if c.isdecimal()
        else " " if unicodedata.category(c).startswith("P") else c
        for c in text
    ).split())


def distance(expected, actual):
    row = list(range(len(actual) + 1))
    for i, word in enumerate(expected, start=1):
        nxt = [i]
        for j, candidate in enumerate(actual, start=1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j - 1] + (word != candidate)))
        row = nxt
    return row[-1]


def score(lines):
    by_lang = defaultdict(lambda: {"cases": 0, "words": 0, "before": 0, "after": 0})
    matched = {k: [0, 0, 0] for k in FIELDS}
    ids = set()
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            sample = json.loads(line)
            if sample["consent"] is not True or sample["language"] not in LANGUAGES:
                raise ValueError
            if not sample["id"] or sample["id"] in ids:
                raise ValueError
            ids.add(sample["id"])
            reference = sample["reference"]
            words = normalize(reference["text"]).split()
            if not words or len(words) > 1000:
                raise ValueError
            stats = by_lang[sample["language"]]
            stats["cases"] += 1
            stats["words"] += len(words)
            for col, stage in enumerate(("before", "after"), start=1):
                output = sample[stage]
                actual = normalize(output["text"]).split()
                if len(actual) > 2000:
                    raise ValueError
                stats[stage] += distance(words, actual)
                for field in FIELDS:
                    value = reference.get(field)
                    if value is None or not normalize(value):
                        continue
                    if col == 1:
                        matched[field][0] += 1
                    matched[field][col] += int(normalize(value) == normalize(output.get(field, "")))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError(f"Invalid, duplicate or unconsented row {line_number}") from None

    report = {"cases": len(ids), "wer": {}, "accuracy": {}}
    passed = len(ids) >= 200 and all(key in by_lang for key in LANGUAGES)
    for lang, stats in by_lang.items():
        report["wer"][lang] = {
            "cases": stats["cases"],
            **{key: stats[key] / stats["words"] for key in ("before", "after")},
        }
        if lang in GOALS and report["wer"][lang]["after"] >= GOALS[lang]:
            passed = False
    for key, (total, before, after) in matched.items():
        report["accuracy"][key] = {
            "cases": total, "before": before / total if total else None,
            "after": after / total if total else None,
        }
        if key in ("place", "category") and (not total or after / total <= .90):
            passed = False
    report["meets_targets"] = passed
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paired", type=Path)
    with parser.parse_args().paired.open(encoding="utf-8-sig") as stream:
        try:
            result = score(stream)
        except ValueError as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["meets_targets"] else 1)
