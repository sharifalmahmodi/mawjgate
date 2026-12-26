# Changelog
## 0.5.0 — 2026-12-26
Input contract: the assess payload is validated whole before scoring
and refused by field name (`InputContractError`; CLI exits 2, no
sheet). Pre-registered benchmark, 38 one-field corruptions of the
Chapala example; legacy measured live with unmodified 0.4.0 before
the fix, reproduced labelled in-script: 0.4.0 silently scored 30/38
(7 unnamed crashes, 1 refusal), 15 harmful (storm.lat=999 -> every
segment WATCH, 0 kits; negative population -> Al Mukalla lost its
team; negative shelter_capacity -> -10,550/12,650 kits; future
advisory clamped to age 0/fresh; teams=2.9 truncated, teams=True = 1
team). 0.5.0 refuses 38/38 by field name; gate_for(NaN) and direct
marsa_allocate inputs are guarded too. Clean gates/kits identical;
headline metrics declared unchanged, not re-run
(scripts/input_contract_benchmark.py, docs/input-contract.json).
32 tests.
## 0.4.0 — 2026-12-25
Model artifact contract: `model.json` is validated whole on load
(and when a caller passes a dict in) and refused by field name
(`ModelContractError`; CLI exits 3, no sheet). Pre-registered
benchmark, 26 one-field mutations on the real highest-risk Chapala
example segment (Al Mukalla, clean p 0.4400, p_upper 0.5790,
OPEN_SHELTERS); legacy measured live with the unmodified 0.3.0 code
before the fix, then reproduced labelled in-script: 0.3.0 silently
scored 23/26 (3 unnamed crashes), 6 harmful (swapped stump
left/right -> p_upper 0.0001 WATCH; init -20 -> ~0 WATCH; negative
lr -> 0.0016 WATCH; missing safety_kappa silently defaulted to 1.0,
removing the safety inflation, p_upper 0.5790 -> 0.4400). 0.4.0
refuses 26/26 — schema 23 (features exact, lr>0, stumps in-range
finite, Platt a>0, safety_kappa>=1 required, recurvature table
BASIN|band keys with finite values, horizon_h/impact_km/impact_kt
positive finite, label/trained_on provenance) + embedded sha256 3,
neither claimed to do the other's job. Sheet carries model
fingerprint e7a1384f69cc3bb4 + as_of validity line. Model values
unchanged (label/trained_on/sha256 fields added); clean
p/p_upper/gate identical; headline metrics declared unchanged, not
re-run (scripts/artifact_integrity_benchmark.py,
docs/artifact-integrity.json). 28 tests.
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
