import argparse
import json
from collections import Counter
from pathlib import Path


KEY_FIELDS = ("domain", "scenario", "task_variant", "prompt_condition", "model", "mode", "run_idx")


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--exclude-model", action="append", default=[])
    return parser.parse_args()


def main():
    args = parse_args()
    results_dir = Path(args.results_dir)

    rows = []
    for path in results_dir.glob("*.jsonl"):
        if "smoke" in path.name:
            continue
        if any(excl in path.name for excl in args.exclude_model):
            continue
        with path.open() as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append((path.name, json.loads(line)))

    print(f"Total rows: {len(rows)}")

    missing_fields = Counter()
    key_counts = Counter()
    errors = 0

    for filename, row in rows:
        for field in KEY_FIELDS:
            if field not in row:
                missing_fields[field] += 1
        key = tuple(row.get(k) for k in KEY_FIELDS)
        key_counts[key] += 1
        if row.get("error") not in [False, None, ""]:
            errors += 1

    dupes = sum(1 for k, v in key_counts.items() if v > 1)

    print(f"Duplicate keys: {dupes}")
    print(f"Error rows: {errors}")

    if missing_fields:
        print("Missing fields:")
        for field, count in missing_fields.items():
            print(f"  {field}: {count}")


if __name__ == "__main__":
    main()
