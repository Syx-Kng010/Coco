#!/usr/bin/env python3
"""Recompute validity from saved raw output, without repeating any inference.

Older workflow evaluator rows stopped parsing after business validation failed,
which incorrectly counted schema-valid JSON as invalid JSON.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.parser import parse_output
from core.validator import load_schema, validate_output
from evaluation.metrics import summarize
from jsonschema import Draft202012Validator


def refresh(directory):
    path = directory / "requests.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for row in rows:
        row.update(json_valid=False, schema_valid=False, business_valid=False)
        try:
            actual = parse_output(row["raw_content"])
            row.update(actual_output=actual, json_valid=True)
            Draft202012Validator(load_schema()).validate(actual)
            row["schema_valid"] = True
            validate_output(actual)
            row["business_valid"] = True
        except Exception:
            pass
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    previous = json.loads((directory / "summary.json").read_text())
    summary = {**previous, **summarize(rows)}
    summary["goals"] = previous["goals"]
    (directory / "summary.json").write_text(json.dumps(summary, indent=2))
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["validity_note"] = "JSON/schema/business validity recomputed independently from unchanged raw output by scripts/refresh_metrics.py. Task scores and timings unchanged."
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("matrix", type=Path)
    args = parser.parse_args()
    comparisons = []
    for file in sorted(args.matrix.glob("*/*/summary.json")):
        summary = refresh(file.parent)
        comparisons.append({"model": file.parent.parent.name, "prompt": file.parent.name, **summary})
    (args.matrix / "comparison.json").write_text(json.dumps(comparisons, indent=2))


if __name__ == "__main__":
    main()
