"""Aggregate eval_nav result JSON files into CSV and Markdown summaries."""
import argparse
import csv
import json
import statistics
from collections import Counter
from pathlib import Path


def success(row):
    value = row.get("success")
    if value is not None:
        return bool(value)
    actual = row.get("actual_remaining_m")
    return row.get("status") == "reached" and actual is not None and actual <= 0.35


def strict(row):
    value = row.get("success_strict")
    if value is not None:
        return bool(value)
    actual = row.get("actual_remaining_m")
    return row.get("status") == "reached" and actual is not None and actual <= 0.22


def reached_within(row, radius):
    actual = row.get("actual_remaining_m")
    raw = row.get("raw_status") or row.get("status")
    return raw == "reached" and actual is not None and actual <= radius


def median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 3) if values else None


def summarize(rows, label, bin_name):
    selected = [r for r in rows if bin_name == "all" or r.get("bin") == bin_name]
    n = len(selected)
    if not n:
        return None
    status = Counter(r.get("status") for r in selected)
    visual = [r.get("visual") or {} for r in selected]
    paths = []
    for r in selected:
        planned, actual_path = r.get("planned_m"), r.get("path_m")
        if planned and actual_path:
            paths.append(actual_path / planned)
    return dict(
        label=label, bin=bin_name, n=n,
        success=round(sum(success(r) for r in selected) / n, 3),
        success_strict=round(sum(strict(r) for r in selected) / n, 3),
        success_50cm=round(sum(reached_within(r, 0.5) for r in selected) / n, 3),
        reached=round(status.get("reached", 0) / n, 3),
        timeout=round(status.get("timeout", 0) / n, 3),
        failed=round(status.get("failed", 0) / n, 3),
        exception=round(status.get("exception", 0) / n, 3),
        contact=round(sum(bool(r.get("contact")) for r in selected) / n, 3),
        fallen=round(sum(bool(r.get("fallen")) for r in selected) / n, 3),
        median_time_s=median(r.get("elapsed_s") for r in selected),
        median_path_ratio=median(paths),
        median_actual_remaining_m=median(r.get("actual_remaining_m") for r in selected),
        median_max_pos_error_m=median(r.get("max_pos_error_m") for r in selected),
        median_max_yaw_error_deg=median(r.get("max_yaw_error_deg") for r in selected),
        accepted=sum(v.get("accepted", 0) for v in visual),
        no_match=sum(v.get("no_match", 0) for v in visual),
        rejected=sum(v.get("rejected", 0) for v in visual),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("docker/results"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    all_rows, summaries = [], []
    for path in args.paths:
        payload = json.loads(path.read_text())
        rows = payload.get("rows", [])
        label = payload.get("mode") or path.stem
        for row in rows:
            item = dict(row)
            item["label"] = label
            item["source"] = str(path)
            item["success"] = success(row)
            item["success_strict"] = strict(row)
            all_rows.append(item)
        for bin_name in ("all", "short", "medium", "long"):
            summary = summarize(rows, label, bin_name)
            if summary:
                summaries.append(summary)
    fields = list(summaries[0].keys()) if summaries else []
    with (args.out / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summaries)
    with (args.out / "episodes.csv").open("w", newline="", encoding="utf-8") as handle:
        keys = sorted({key for row in all_rows for key in row if key != "trace"})
        writer = csv.DictWriter(handle, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)
    columns = ["label", "bin", "n", "success", "success_strict", "success_50cm", "reached", "timeout",
               "contact", "fallen", "median_time_s", "median_path_ratio",
               "median_actual_remaining_m", "median_max_pos_error_m", "accepted", "no_match", "rejected"]
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in summaries:
        lines.append("| " + " | ".join(str(row[c]) for c in columns) + " |")
    text = "\n".join(lines) + "\n"
    (args.out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"wrote {args.out / 'summary.csv'} and {args.out / 'episodes.csv'}")


if __name__ == "__main__":
    main()
