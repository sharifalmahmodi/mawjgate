# Changelog
## 0.3.0 — 2026-12-24
Shelter kits are no longer stranded by pallet flooring. When total
need exceeded supply, each allocated segment's proportional share was
floored to a 50-kit pallet and the remainders dropped: over 1,250
preregistered scenario/supply combinations (Chapala example needs,
equal-need sets n=2..12, 200 seeded varied-need sets disclosed as
synthetic; supplies 100–8,000, supply < total need) the legacy
formula stranded a median 25.0% of supply (11.25% median on the 68
realistic Chapala + equal-need combinations), worst 100%, with 174
all-zero cases where every segment got 0 kits despite supply >= 100
(23 realistic); on the Chapala needs at supply 8,000 it stranded 150
kits (1.875%). MARSA now apportions scarce kits by largest remainder,
keeping 50-kit pallets: exactly min(supply, total need) distributed
(0 stranded in all 1,250 combinations), never over need, max
deviation from exact proportional share 44.44 kits, behaviour
unchanged when supply covers need. Negative teams/shelter_kits are
refused with ValueError. Benchmark:
scripts/kits_apportionment_benchmark.py,
docs/kits-apportionment.json. 23 tests. No model retrain; headline
metrics unchanged.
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
