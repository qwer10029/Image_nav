"""Paired success comparison for two eval_nav result files."""
import argparse
import json
import math
from pathlib import Path


def success(row):
    if row.get("success") is not None:
        return bool(row["success"])
    actual = row.get("actual_remaining_m")
    return row.get("status") == "reached" and actual is not None and actual <= 0.35


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    args = parser.parse_args()
    a = json.loads(args.a.read_text())
    b = json.loads(args.b.read_text())
    ka = {(r["task"], r.get("sensor_seed")): r for r in a["rows"]}
    kb = {(r["task"], r.get("sensor_seed")): r for r in b["rows"]}
    common = sorted(set(ka) & set(kb))
    sa = [success(ka[k]) for k in common]
    sb = [success(kb[k]) for k in common]
    b01 = sum(1 for x, y in zip(sa, sb) if x and not y)
    b10 = sum(1 for x, y in zip(sa, sb) if not x and y)
    n = b01 + b10
    if n:
        tail = sum(math.comb(n, k) for k in range(min(b01, b10) + 1)) / 2 ** n
        p = min(1., 2 * tail)
    else:
        p = 1.
    print(json.dumps(dict(
        a=str(args.a), b=str(args.b), n=len(common),
        a_success=round(sum(sa) / len(sa), 3), b_success=round(sum(sb) / len(sb), 3),
        delta=round((sum(sb) - sum(sa)) / len(common), 3),
        only_a=b01, only_b=b10, mcnemar_p=round(p, 6)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
