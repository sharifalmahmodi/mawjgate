# Changelog
## 0.2.0 — 2026-12-24
Missing motion is refused, not invented. `heading_deg`/`speed_kt`
were documented required but silently defaulted to north/stationary;
replaying 2,824 real IBTrACS snapshots (2015+, 80,946 segment
judgements) showed omitting heading flipped 35.6% of segment gates,
dangerously downgraded 15.9%, and downgraded 3,183 OPEN_SHELTERS
judgements (speed omission: 7.4% flips, 7.0% dangerous downgrades).
`assess()` now refuses missing heading/speed like a missing fix;
explicit 0 (north/stationary) is still accepted.
`dist2land_km == 0` (over land) is preserved instead of replaced by
segment distance (no shipped stump splits on it; reporting
correctness only). Benchmark: scripts/missing_motion_benchmark.py,
docs/missing-motion.json. 18 tests. No model retrain; headline
metrics unchanged.
## 0.1.0 — 2026-12-20
First release. Segment damaging-impact model (IBTrACS since 1980,
grouped-by-storm + temporal + leave-North-Indian-out validation),
cost-ratio gate with calibrated safety kappa, stale-advisory
refusal, MARSA allocation, adapted-CLIPER ETA, Arabic control
sheet, GitHub Action, full docs and reproducible training.
