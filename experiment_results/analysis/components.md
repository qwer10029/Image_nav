common episodes: 48
| cell | n | success | success_ci | strict | timeout | contact | median_time_s | median_path_ratio | median_actual_remaining_m | median_max_pos_error_m | accepted | no_match | rejected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1_eo_r0 | 48 | 0.604 | (0.463, 0.73) | 0.188 | 0.083 | 0.125 | 15.1 | 0.999 | 0.316 | 0.326 | 494 | 180 | 321 |
| v1_eo_r1 | 48 | 0.875 | (0.753, 0.941) | 0.312 | 0.0 | 0.021 | 15.1 | 0.976 | 0.261 | 0.321 | 627 | 61 | 87 |
| v1_et_r0 | 48 | 0.833 | (0.704, 0.913) | 0.417 | 0.0 | 0.021 | 14.79 | 0.955 | 0.239 | 0.206 | 704 | 56 | 0 |
| v1_et_r1 | 48 | 0.833 | (0.704, 0.913) | 0.417 | 0.0 | 0.021 | 14.79 | 0.955 | 0.239 | 0.206 | 704 | 56 | 0 |
| v2_eo_r0 | 48 | 0.688 | (0.547, 0.801) | 0.229 | 0.021 | 0.021 | 14.8 | 0.965 | 0.313 | 0.218 | 1172 | 206 | 239 |
| v2_eo_r1 | 48 | 0.896 | (0.778, 0.955) | 0.312 | 0.0 | 0.0 | 14.8 | 0.964 | 0.267 | 0.216 | 1316 | 110 | 76 |
| v2_et_r0 | 48 | 0.646 | (0.504, 0.766) | 0.479 | 0.0 | 0.021 | 14.79 | 0.949 | 0.23 | 0.174 | 1365 | 117 | 2 |
| v2_et_r1 | 48 | 0.646 | (0.504, 0.766) | 0.479 | 0.0 | 0.021 | 14.79 | 0.949 | 0.23 | 0.174 | 1365 | 117 | 2 |

Factor effects on success:
visual_hz_2_vs_1: mean=-0.068 CI=(-0.1667, 0.026)
ekf_tuned_vs_original: mean=-0.026 CI=(-0.1719, 0.1094)
reanchor_on_vs_off: mean=+0.120 CI=(0.0677, 0.1771)

Two-way interactions:
visual_hz x ekf: mean=-0.120 CI=(-0.1771, -0.0625)
visual_hz x reanchor: mean=-0.016 CI=(-0.0521, 0.0208)
ekf x reanchor: mean=-0.120 CI=(-0.1667, -0.0729)

Marginal paired tests:
visual_hz: 16/29 discordant, McNemar p=0.072454
ekf: 36/41 discordant, McNemar p=0.648791
reanchor: 25/2 discordant, McNemar p=0.000006
