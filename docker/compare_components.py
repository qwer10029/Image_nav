"""Analyze the 2^3 visual_hz x EKF x reanchor component ablation."""
import argparse
import json
from pathlib import Path
from compare_matrix import bootstrap_mean, load, mcnemar_exact, summarize, success, wilson

ORDER = ["v1_eo_r0", "v1_eo_r1", "v1_et_r0", "v1_et_r1",
         "v2_eo_r0", "v2_eo_r1", "v2_et_r0", "v2_et_r1"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dir", type=Path)
    parser.add_argument("--out", type=Path, default=Path("experiment_results/analysis/components"))
    args = parser.parse_args()
    data = {}
    for label in ORDER:
        label, rows = load(args.dir / f"{label}.json")
        data[label] = rows
    common = sorted(set.intersection(*(set(rows) for rows in data.values())))
    print(f"common episodes: {len(common)}")
    summary = {}
    for label, rows in data.items():
        summary[label] = summarize([rows[key] for key in common])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    columns = ["n", "success", "success_ci", "strict", "timeout", "contact", "median_time_s",
               "median_path_ratio", "median_actual_remaining_m", "median_max_pos_error_m",
               "accepted", "no_match", "rejected"]
    print("| cell | " + " | ".join(columns) + " |")
    print("|" + "|".join(["---"] * (len(columns) + 1)) + "|")
    for label in ORDER:
        s = summary[label]
        print("| %s | %s |" % (label, " | ".join(str(s[c]) for c in columns)))

    def effect(pairs):
        # pairs: list of (label_off, label_on); average per episode over pairs.
        values = []
        for key in common:
            values.append(sum(success(data[on][key]) - success(data[off][key]) for off, on in pairs) / len(pairs))
        return values

    effects = {
        "visual_hz_2_vs_1": effect([(f"v1_e{e}_r{r}", f"v2_e{e}_r{r}")
                                    for e in ("o", "t") for r in (0, 1)]),
        "ekf_tuned_vs_original": effect([(f"v{v}_eo_r{r}", f"v{v}_et_r{r}")
                                         for v in (1, 2) for r in (0, 1)]),
        "reanchor_on_vs_off": effect([(f"v{v}_e{e}_r0", f"v{v}_e{e}_r1")
                                      for v in (1, 2) for e in ("o", "t")]),
    }
    print("\nFactor effects on success:")
    for name, values in effects.items():
        print("%s: mean=%+.3f CI=%s" % (name, sum(values) / len(values), bootstrap_mean(values)))
    # Two-way interaction terms on episode-level success.
    interactions = {
        "visual_hz x ekf": [((success(data[f"v2_et_r{r}"][k]) - success(data[f"v2_eo_r{r}"][k]))
                             - (success(data[f"v1_et_r{r}"][k]) - success(data[f"v1_eo_r{r}"][k]))) / 2
                            for k in common for r in (0, 1)],
        "visual_hz x reanchor": [((success(data[f"v2_e{e}_r1"][k]) - success(data[f"v2_e{e}_r0"][k]))
                                  - (success(data[f"v1_e{e}_r1"][k]) - success(data[f"v1_e{e}_r0"][k]))) / 2
                                 for k in common for e in ("o", "t")],
        "ekf x reanchor": [((success(data[f"v{v}_et_r1"][k]) - success(data[f"v{v}_et_r0"][k]))
                            - (success(data[f"v{v}_eo_r1"][k]) - success(data[f"v{v}_eo_r0"][k]))) / 2
                           for k in common for v in (1, 2)],
    }
    print("\nTwo-way interactions:")
    for name, values in interactions.items():
        print("%s: mean=%+.3f CI=%s" % (name, sum(values) / len(values), bootstrap_mean(values)))

    # Pairwise marginal success tests, pooling over the other two factors.
    def marginal(pairs):
        a = [success(data[off][key]) for key in common for off, _ in pairs]
        b = [success(data[on][key]) for key in common for _, on in pairs]
        b01 = sum(1 for x, y in zip(a, b) if x and not y)
        b10 = sum(1 for x, y in zip(a, b) if not x and y)
        return b01, b10, mcnemar_exact(b01, b10)
    print("\nMarginal paired tests:")
    for name, pairs in {
        "visual_hz": [(f"v1_e{e}_r{r}", f"v2_e{e}_r{r}") for e in ("o", "t") for r in (0, 1)],
        "ekf": [(f"v{v}_eo_r{r}", f"v{v}_et_r{r}") for v in (1, 2) for r in (0, 1)],
        "reanchor": [(f"v{v}_e{e}_r0", f"v{v}_e{e}_r1") for v in (1, 2) for e in ("o", "t")],
    }.items():
        b01, b10, p = marginal(pairs)
        print("%s: %d/%d discordant, McNemar p=%.6f" % (name, b10, b01, p))


if __name__ == "__main__":
    main()
