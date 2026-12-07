common episodes: 108; labels: ['A', 'B', 'C', 'D']
| cell | n | success | 95% CI | strict | timeout | contact | median s | path/plan | actual rem | max pos err |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 108 | 0.444 | (0.354, 0.538) | 0.176 | 0.231 | 0.241 | 19.0 | 1.093 | 0.348 | 0.38 |
| B | 108 | 0.676 | (0.583, 0.757) | 0.241 | 0.102 | 0.148 | 15.5 | 0.967 | 0.286 | 0.321 |
| C | 108 | 0.602 | (0.508, 0.689) | 0.259 | 0.056 | 0.102 | 16.1 | 0.988 | 0.314 | 0.19 |
| D | 108 | 0.537 | (0.443, 0.628) | 0.343 | 0.0 | 0.009 | 15.0 | 0.934 | 0.336 | 0.19 |

Paired success comparisons (B - A means B minus A):
B vs A: delta=+0.231 CI=(0.1389, 0.3241); discordant=29/4; McNemar p=0.000011
C vs A: delta=+0.157 CI=(0.0093, 0.2963); discordant=42/25; McNemar p=0.049800
D vs A: delta=+0.093 CI=(-0.0556, 0.2407); discordant=38/28; McNemar p=0.267812
D vs B: delta=-0.139 CI=(-0.2778, 0.0); discordant=22/37; McNemar p=0.067445
D vs C: delta=-0.065 CI=(-0.1481, 0.0185); discordant=7/14; McNemar p=0.189247

Main effects:
policy (straight - temporal): mean=+0.083 CI=(0.0231, 0.1481)
localization (new - original): mean=+0.009 CI=(-0.1157, 0.1389)
interaction: mean=-0.296 CI=(-0.4167, -0.1759)

Paired continuous deltas (episode-level):
elapsed_s D-A: median=-3.200 CI=(-18.615, -11.0034)
path_m D-A: median=-0.420 CI=(-1.1263, -0.712)
max_pos_error_m D-A: median=-0.107 CI=(-0.2689, -0.1759)
actual_remaining_m D-A: median=-0.017 CI=(-0.3863, -0.1472)
