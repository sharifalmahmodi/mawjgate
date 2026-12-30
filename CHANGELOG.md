# Changelog
## 0.8.0 — 2026-12-30
Text door: the three JSON text doors (assess input, gate payloads,
model artifact) now decode strictly instead of plain `json.load` —
duplicate keys at any depth (incl. escaped-key and identical-value
duplicates), `NaN`/`Infinity`/`-Infinity` constants, float overflow
(`1e999`), integers over 30 digits, nesting over 100, invalid UTF-8
and lone surrogates are refused by name before any contract or
scoring (assess exit 2, gate/model exit 3, existing conventions).
Measured live on unmodified 0.7.0 with the Chapala example (control
teams 4, kits 8000, 4 segments allocated, max p_upper 0.5790,
uncovered 2,599): duplicate teams 4-then-1 (also escaped key) cut
allocation to 1 segment, uncovered 37,920, exit 0; duplicate storm
wind_kt 110-then-30 downgraded both OPEN_SHELTERS to PREPARE;
nested duplicate population changed uncovered to 1,019;
NaN/Infinity/1e999 in `_`-metadata scored; 5000-digit integer /
depth-10000 nesting / invalid UTF-8 / lone surrogate crashed with
unnamed tracebacks; gate candidate with duplicate teams 1-then-4
passed; model.json with duplicate `safety_kappa` 1.0-then-shipped
loaded. After: pre-registered bars B1-B5 all pass (assess duplicates,
assess constants/oversized/deep/UTF-8, gate door, model door,
controls byte-identical to 0.7.0 by stdout sha256). Residuals
declared: identical-value duplicates refused; dict-API callers
bypass the text door (parsed-dict contracts still apply);
digit/depth limits apply inside `_`-metadata too. Headline metrics
unchanged, not re-run. scripts/text_door_benchmark.py +
docs/text-door.json; 5 new tests (42 total).
## 0.7.0 — 2026-12-29
CI gate scenario identity: the gate documented that only
teams/shelter_kits/action_hours may differ between baseline and
candidate, but segment identity covered only
name/district/lat/lon/population, while vulnerability/boats/
travel_hours/shelter_capacity drive value, allocation and kits.
Measured live on unmodified 0.6.0 with pre-registered bars
(scripts/gate_identity_benchmark.py, docs/gate-identity.json):
teams 4 -> 2 / kits 8,000 -> 500 on the Chapala fixture honestly
fails (covered 97.8% -> 81.4%, uncovered 2,599 -> 22,495), but with
vulnerability zeroed on non-OPEN_SHELTERS segments it passed at
100% covered / 0 uncovered (travel_hours=720 there also passed,
99.6% / 382); over 33 tamper cases 0.6.0 refused 0 and silently
judged all 33. 0.7.0 identity is the whole payload minus an
allowlist of may-differ keys (teams/shelter_kits/action_hours +
advisory_time, judged for staleness); any other difference refuses
by path (GateRefusal, CLI exit 3), 33/33. Controls unchanged
(identical passes; honest cut/regressed fail; stale candidate a
violation; response-only changes judged). Breaking/declared:
non-identical-but-equivalent payloads (missing optional vs explicit
default, extra keys, different as_of) are now refused — regenerate
the baseline from the same scenario; kits_used is still not gated
directly, so a kits-only cut can pass. Headline metrics declared
unchanged, not re-run. 37 tests.
## 0.6.0 — 2026-12-27
CI cyclone-allocation gate: `mawjgate gate --baseline --candidate`
assesses both payloads (same storm/segments required; only
teams/shelter_kits/action_hours may differ) and exits 1 naming
violations when covered expected-people share drops >2pp, worst
critical district (OPEN_SHELTERS district) share drops >2pp,
uncovered OPEN_SHELTERS count rises, or uncovered expected people
rises >2%; stale candidate vs fresh baseline is a violation,
both-stale/mismatch/invalid refuse by name exit 3. Legacy measured
live on 0.5.0: gate invalid choice, assess exit 0 on baseline and
on regressed 1-team/500-kit Chapala payload (uncovered 2,599 ->
37,920, Hadibu OPEN_SHELTERS uncovered). Composite action gains
baseline/candidate inputs; CI cyclone-gate job runs shipped action
on passing pair, asserts regressed exits 1
(scripts/ci_gate_benchmark.py, docs/ci-gate.json). Headline metrics
declared unchanged, not re-run. 34 tests.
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
