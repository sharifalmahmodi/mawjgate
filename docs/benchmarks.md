# Benchmarks (all numbers from docs/evaluation.json)
Data: IBTrACS v04r01 since 1980 (public domain) + GeoNames
cities15000 (CC BY 4.0). 4,854 storms, 11,788
daily snapshots (wind >=34 kt, within 1,500 km of land),
419,488 sampled storm x segment rows
(90,838 positives; negatives hard-mined 20 nearest +
20 random with sampling weights; weighted prevalence
3.0%). Label: centre within 150 km of
the segment at >=64 kt within 72 h.

## Skill
| Validation | AUC | AP | Brier |
|---|---:|---:|---:|
| Grouped-by-storm 5-fold | 0.922 | 0.782 | 0.142 |
| Temporal 2015+ | 0.930 | 0.788 | 0.138 |
| Leave-North-Indian-out | 0.890 | 0.758 | 0.157 |
| Logistic (temporal) | 0.934 | 0.774 | 0.084 |
| Heuristic wind/dist/align (temporal) | 0.775 | 0.526 | 0.152 |

Printed honestly: logistic beats the shipped stumps on temporal
AUC and sampled Brier; the stumps win AP (the ranking quality at
the top, where teams are allocated) and are calibrated to true
candidate prevalence via sampling weights, which sampled Brier
penalises. Full-candidate 2015+ (every third held-out snapshot, all candidates, no negative sampling):
247,635 rows, prevalence 3.3%, AUC 0.928,
AP 0.353, Brier 0.025.

Calibration bins (full candidates): p 0-0.01: n=171,111, mean 0.002, realised 0.003; p 0.01-0.04: n=36,873, mean 0.021, realised 0.018; p 0.04-0.12: n=21,710, mean 0.068, realised 0.081; p 0.12-0.3: n=11,687, mean 0.195, realised 0.248; p 0.3-0.6: n=6,239, mean 0.398, realised 0.369; p 0.6-1.01: n=15, mean 0.608, realised 1.000

## Feature ablations (temporal)
| Removed | AUC | AP |
|---|---:|---:|
| geometry | 0.764 | 0.442 |
| intensity | 0.929 | 0.784 |
| context | 0.931 | 0.788 |

Geometry carries the model, as it should; intensity and context
are small corrections, printed rather than hidden.

## Safety kappa
kappa 1.75: WATCH-cleared share 76.5%,
realised damaging impact among cleared
0.5% vs declared tolerance
0.5% (grouped out-of-fold, sampling-weighted).

## Adapted CLIPER before/after
72 h position error on 3,356 snapshots of 2015+ storms,
recurvature table fitted on 1980-2014 only: plain persistence
mean 875 km / median
712 km; drift-adjusted mean
843 km / median 705 km.
A modest, real improvement; ETA feasibility uses the adjusted
heading, the probability model does not.

## MARSA backtest
582 snapshots (2015+, wind >=50 kt, at least one
impacted segment), full candidate sets, 5 teams, probabilities
from the pre-2015 model (fully out of sample). Capture = share
of impacted population in allocated segments.

| Policy | Pop capture | Segment capture |
|---|---:|---:|
| MARSA | 43.9% | 5.2% |
| MARSA no equity | 43.7% | 5.2% |
| MARSA no redundancy | 43.7% | 5.2% |
| MARSA no feasibility | 44.4% | 5.2% |
| MARSA no travel | 43.9% | 5.2% |
| prob x pop | 44.0% | 5.0% |
| prob only | 6.6% | 8.2% |
| pop only | 35.6% | 2.2% |
| nearest | 4.0% | 5.7% |
| random | 1.6% | 2.3% |

Worst-country MARSA capture (equity check): MO 0.0%, HN 0.0%, NI 0.0%, CR 7.8%, GP 12.5%.
Ablation deltas are read as printed: a component that does not
raise capture is kept only for its declared operational reason
(equity, feasibility honesty), never silently.

## Kits apportionment (0.3.0)
Pre-0.3.0, scarce shelter kits were split proportional to need with
each share floored to a 50-kit pallet and the remainders dropped.
Preregistered benchmark (scripts/kits_apportionment_benchmark.py,
docs/kits-apportionment.json): Chapala example needs
(8,000/6,000/25,000/30,000/8,000/40,000), equal-need sets n=2..12
(2,000 each), and 200 seeded varied-need sets (synthetic needs,
disclosed; supporting evidence only), supplies
100/200/400/1,000/4,000/8,000, counting only supply < total need:
1,250 combinations (68 realistic Chapala + equal-need).

|  | Legacy flooring | Largest-remainder (0.3.0) |
|---|---:|---:|
| Worst stranded share of supply | 100% | 0% |
| Median stranded share | 25.0% (11.25% realistic) | 0% |
| Worst stranded kits | 450 | 0 |
| All-zero cases (supply >= 100) | 174 (23 realistic) | 0 |
| Max deviation from exact share | 49.90 kits | 44.44 kits |

Chapala needs at supply 8,000: legacy stranded 150 kits (1.875%);
at supply 100 it stranded all 100. The fix distributes exactly
min(supply, total need), never exceeds a segment's need, and is
unchanged when supply covers need. The high legacy median reflects
the preregistered grid — small supplies against large needs, where
50-kit flooring is coarse — and is printed with that context, not as
a field estimate.
