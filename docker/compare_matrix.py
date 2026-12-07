"""Paired analysis for the A/B/C/D policy x localization matrix."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import statistics


def wilson(successes, n, z=1.96):
    if not n:
        return (None, None)
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(center - half, 3), round(center + half, 3))


def mcnemar_exact(b, c):
    n = b + c
    if not n:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return round(min(1.0, 2 * tail), 6)


def bootstrap_mean(values, draws=10000, seed=0):
    values = list(values)
    if not values:
        return (None, None)
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        means.append(sum(rng.choice(values) for _ in values) / len(values))
    means.sort()
    return (round(means[int(.025 * draws)], 4), round(means[int(.975 * draws) - 1], 4))


def success(row):
    if row.get("success") is not None:
        return bool(row["success"])
    actual = row.get("actual_remaining_m")
    return row.get("status") == "reached" and actual is not None and actual <= 0.35


def load(path):
    payload = json.loads(Path(path).read_text())
    label = payload.get("mode") or Path(path).stem
    return label, {(r["task"], r.get("sensor_seed")): r for r in payload.get("rows", [])}


def summarize(rows):
    n = len(rows)
    visual = [r.get("visual") or {} for r in rows]
    paths = [r["path_m"] / r["planned_m"] for r in rows if r.get("planned_m") and r.get("path_m")]
    return dict(
        n=n,
        success=round(sum(success(r) for r in rows) / n, 3) if n else None,
        success_ci=wilson(sum(success(r) for r in rows), n),
        strict=round(sum(bool(r.get("success_strict")) for r in rows) / n, 3) if n else None,
        timeout=round(sum(r.get("status") == "timeout" for r in rows) / n, 3) if n else None,
        contact=round(sum(bool(r.get("contact")) for r in rows) / n, 3) if n else None,
        fallen=round(sum(bool(r.get("fallen")) for r in rows) / n, 3) if n else None,
        median_time_s=round(statistics.median([r["elapsed_s"] for r in rows]), 2) if n else None,
        median_path_ratio=round(statistics.median(paths), 3) if paths else None,
        median_actual_remaining_m=round(statistics.median(
            [r["actual_remaining_m"] for r in rows if r.get("actual_remaining_m") is not None]), 3) if n else None,
        median_max_pos_error_m=round(statistics.median(
            [r["max_pos_error_m"] for r in rows if r.get("max_pos_error_m") is not None]), 3) if n else None,
        accepted=sum(v.get("accepted", 0) for v in visual),
        no_match=sum(v.get("no_match", 0) for v in visual),
        rejected=sum(v.get("rejected", 0) for v in visual),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs=4, type=Path, help="A B C D result JSON files")
    parser.add_argument("--out", type=Path, default=Path("docker/results/matrix_analysis"))
    args = parser.parse_args()
    data = [load(path) for path in args.paths]
    labels = [item[0] for item in data]
    keys = [set(item[1]) for item in data]
    common = sorted(set.intersection(*keys))
    print(f"common episodes: {len(common)}; labels: {labels}")
    summary = {}
    for (label, rows), label_keys in zip(data, keys):
        selected = [rows[key] for key in common]
        summary[label] = summarize(selected)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    (args.out.with_suffix(".json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    lines = ["| cell | n | success | 95% CI | strict | timeout | contact | median s | path/plan | actual rem | max pos err |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for label in labels:
        s = summary[label]
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            label, s["n"], s["success"], s["success_ci"], s["strict"], s["timeout"],
            s["contact"], s["median_time_s"], s["median_path_ratio"],
            s["median_actual_remaining_m"], s["median_max_pos_error_m"]))
    print("\n".join(lines))
    # Paired effects, keyed by episode.
    def pair(name_a, name_b):
        ia, ib = labels.index(name_a), labels.index(name_b)
        a = [success(data[ia][1][key]) for key in common]
        b = [success(data[ib][1][key]) for key in common]
        b01 = sum(1 for x, y in zip(a, b) if x and not y)
        b10 = sum(1 for x, y in zip(a, b) if not x and y)
        diff = [y - x for x, y in zip(a, b)]
        ci = bootstrap_mean(diff)
        print("%s vs %s: delta=%+.3f CI=%s; discordant=%d/%d; McNemar p=%.6f" % (
            name_b, name_a, sum(diff) / len(diff), ci, b10, b01, mcnemar_exact(b01, b10)))
        return b01, b10

    print("\nPaired success comparisons (B - A means B minus A):")
    for name_a, name_b in (("A", "B"), ("A", "C"), ("A", "D"), ("B", "D"), ("C", "D")):
        pair(name_a, name_b)
    # Main effects and interaction on episode-level success.
    A, B, C, D = [data[i][1] for i in range(4)]
    policy = [((success(B[k]) - success(A[k])) + (success(D[k]) - success(C[k]))) / 2 for k in common]
    localization = [((success(C[k]) - success(A[k])) + (success(D[k]) - success(B[k]))) / 2 for k in common]
    interaction = [((success(D[k]) - success(C[k])) - (success(B[k]) - success(A[k]))) for k in common]
    print("\nMain effects:")
    for name, values in (("policy (straight - temporal)", policy),
                         ("localization (new - original)", localization),
                         ("interaction", interaction)):
        print("%s: mean=%+.3f CI=%s" % (name, sum(values) / len(values), bootstrap_mean(values)))
    # Continuous paired differences for time and path.
    print("\nPaired continuous deltas (episode-level):")
    for metric in ("elapsed_s", "path_m", "max_pos_error_m", "actual_remaining_m"):
        values = []
        for key in common:
            if all(data[i][1][key].get(metric) is not None for i in range(4)):
                values.append(data[3][1][key][metric] - data[0][1][key][metric])
        if values:
            print("%s D-A: median=%+.3f CI=%s" % (metric, statistics.median(values), bootstrap_mean(values)))


if __name__ == "__main__":
    main()
