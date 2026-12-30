# MawjGate — last-mile cyclone decision gate

**The forecast tells you where the storm goes. MawjGate tells a
coastal coordinator which segments act tonight, in what order,
with the teams and kits they actually have.**

Chapala (2015) affected up to 1.1 million people in Socotra,
Hadramaut and Shabwah (OCHA); Mekunu (2018) dropped 328 mm on
Salalah in 36 h (WMO); Al-Mahra's early-warning system, sought in
2022, is still inactive (Sana'a Center). The missing layer is not
another forecast — RSMC New Delhi, JTWC, NHC and WeatherNext own
that — it is the segment-level decision: recall which boats, open
which shelters, send the five warden teams where?

## Measured, not asserted
Trained on NOAA IBTrACS best tracks since 1980 (4,854
storms, 11,788 daily snapshots, 419,488
storm x segment rows; damaging impact = centre within 150 km at
>=64 kt within 72 h; GeoNames cities as segment exposure):

- Grouped-by-storm AUC **0.922**, AP 0.782
- Temporal holdout 2015+ AUC **0.930**, AP 0.788
  (logistic AUC 0.934 / AP 0.774;
  wind-distance-alignment heuristic AUC 0.775)
- Leave-North-Indian-out (Arabian Sea basin never trained on)
  AUC **0.890**, AP 0.758
- Full-candidate 2015+ evaluation: 247,635 segment rows,
  prevalence 3.3%, AUC 0.928, AP 0.353
- Safety gate: kappa 1.75 clears 76.5%
  of segments as WATCH with realised damaging impact
  0.5% (declared tolerance 0.5%)
- MARSA allocation backtest (582 snapshots, 2015+
  storms, pre-2015 model, 5 teams): captures
  **43.9%** of impacted population,
  matching the strongest simple ranking (prob x pop
  44.0%) while also guaranteeing
  district equity and lead-time feasibility, and beating it on
  impacted-segment capture (5.2% vs
  5.0%); vs
  35.6% pop-only,
  4.0% nearest,
  1.6% random

![Real CLI output on the Chapala example](docs/screenshots/01-cli-assess.png)
![Measured skill and calibration](docs/screenshots/02-measured-skill.png)
![MARSA policy backtest](docs/screenshots/03-policy-backtest.png)
![Missing-motion benchmark output](docs/screenshots/04-missing-motion.png)
![Kits-apportionment benchmark output](docs/screenshots/05-kits-apportionment.png)

**0.8.0 — text door: a file that says two things is refused, not
scored on the last one.** Every contract above validates an
already-parsed dict, but the three JSON text doors — assess input,
gate payloads, model artifact — used plain `json.load`. Measured
live on unmodified 0.7.0 (Chapala example control teams 4, kits
8,000, 4 segments allocated, max p_upper 0.5790, uncovered 2,599
expected people): a duplicate `teams` 4-then-1 (also via an escaped
key) silently cut allocation to 1 segment and raised uncovered to
37,920 with exit 0, a duplicate storm `wind_kt` 110-then-30
downgraded both OPEN_SHELTERS segments to PREPARE (max p_upper
0.5790 -> 0.0882), and a nested duplicate segment `population`
changed uncovered to 1,019; `NaN`/`Infinity`/`1e999` in `_`-metadata
scored; a 5000-digit integer, depth-10000 nesting, invalid UTF-8 and
a lone surrogate each crashed with an unnamed traceback; a gate
candidate with duplicate `teams` 1-then-4 **passed**; `model.json`
with duplicate `safety_kappa` 1.0-then-shipped loaded (the checksum
sees only the parsed dict). Now all three doors decode strictly:
duplicate keys at any depth, `NaN`/`Infinity` constants, float
overflow, integers over 30 digits, nesting over 100, invalid UTF-8
and lone surrogates are refused by name before any contract or
scoring (assess exit 2, gate/model exit 3 — the existing
conventions). All five pre-registered bars pass and valid controls
are byte-identical to 0.7.0 (example assess and gate stdout sha256
unchanged). Declared residuals: identical-value duplicates are
refused too (the text is ambiguous even when both copies agree);
dict-API callers bypass the text door by construction, with the
parsed-dict contracts still applying; the digit/depth limits apply
inside `_`-metadata too. Headline metrics unchanged, not re-run.
Reproduce: `PYTHONPATH=src python3 scripts/text_door_benchmark.py`
([docs/text-door.json](docs/text-door.json)). Screenshot below is a
PIL rendering of the real benchmark output, labelled as such in the
image.

![Text door: duplicate teams and NaN refused by name, bars B1-B5 (PIL rendering of real benchmark output)](docs/screenshots/10-text-door.png)

**0.7.0 — the CI gate can no longer be passed by rewriting who is
at risk.** The 0.6.0 gate documents that only response config
(teams/shelter_kits/action_hours) may differ between baseline and
candidate, but segment identity was checked on five fields only
(name/district/lat/lon/population) — while `vulnerability`, `boats`,
`travel_hours` and `shelter_capacity` also drive segment value,
allocation and kits. Measured live on the unmodified 0.6.0 with
pre-registered bars (`scripts/gate_identity_benchmark.py`): cutting
teams 4 -> 2 and kits 8,000 -> 500 on the Chapala fixture honestly
**fails** (covered 97.8% -> 81.4%, uncovered 2,599 -> 22,495 expected
people), yet the same cut with `vulnerability` zeroed on the
non-OPEN_SHELTERS segments **passed** at 100% covered / 0 uncovered,
as did `travel_hours=720` on those segments (99.6% / 382). Over a
33-case tamper grid (9 combined rewrites + 24 single-field extremes)
0.6.0 refused **0/33** and silently judged all 33. 0.7.0 defines
scenario identity as the whole payload minus an allowlist of keys
that may differ (teams/shelter_kits/action_hours, plus
`advisory_time`, whose staleness is judged as a violation) and
refuses **33/33 by differing path** (e.g.
`segments[1].vulnerability`, `as_of`; CLI exit 3). Controls
unchanged: identical passes, honest cut and regressed fixture fail,
stale candidate is a named violation, response-config-only changes
are still judged. Declared losses/residuals: semantically equivalent
but non-identical payloads are now refused (missing optional field
vs explicit default, extra annotation keys, a different `as_of`) —
regenerate the baseline from the same scenario; gate metrics still
do not directly gate `kits_used`, so a kits-only cut with teams
unchanged can pass; headline IBTrACS metrics unchanged, not re-run.
Reproduce: `PYTHONPATH=src python3 scripts/gate_identity_benchmark.py`
([docs/gate-identity.json](docs/gate-identity.json)). Screenshot
below is a PIL rendering of the real benchmark output, labelled as
such in the image.

![Gate-identity benchmark: tampered candidates refused by path (PIL rendering of real benchmark output)](docs/screenshots/09-gate-identity.png)

**0.6.0 — a CI gate that fails when a response config leaves
OPEN_SHELTERS uncovered.** `assess` exited 0 whatever it printed, and
the shipped GitHub Action only ran `assess` — so cutting teams/kits
until an OPEN_SHELTERS segment lost its team passed any pipeline
silently. Measured live on 0.5.0 first: Chapala fixture baseline
(4 teams/8,000 kits) uncovered 2,599 expected people, 0 OPEN_SHELTERS
uncovered; regressed (1 team/500 kits) uncovered 37,920 with Hadibu
(Socotra) OPEN_SHELTERS uncovered — exit 0 both ways, and `gate` was
an invalid choice. 0.6.0 adds `mawjgate gate --baseline <payload>
--candidate <payload>`: both payloads must describe the same storm
and segments (only teams/shelter_kits/action_hours may differ), and
the gate exits 1 naming violations when covered expected-people
share drops >2pp (97.8% -> 68.6% on the fixture), worst critical
district share drops >2pp (100% -> 0%, Socotra), uncovered
OPEN_SHELTERS rises at all (0 -> 1), or uncovered expected people
rises >2% (2,599 -> 37,920); a stale candidate against a fresh
baseline is a named violation, both-stale/mismatched payloads refuse
by name (exit 3). The composite Action gains baseline/candidate
inputs (assess mode unchanged); CI runs the shipped Action on the
passing pair and asserts the regressed pair exits 1. Declared
residual: policy gate over one storm scenario, operator thresholds;
passing does not prove field outcomes. Headline IBTrACS metrics
unchanged, not re-run. Reproduce:
`PYTHONPATH=src python3 scripts/ci_gate_benchmark.py`
([docs/ci-gate.json](docs/ci-gate.json)). Screenshot below is a PIL
rendering of the real gate output, labelled as such in the image.

![CI gate benchmark: regressed candidate fails by name (PIL rendering of real gate output)](docs/screenshots/08-ci-gate.png)

**0.5.0 — the input payload is validated whole, or refused by
name.** assess() checked only that the storm fix fields were present:
one corrupt field produced a confident, wrong sheet. Pre-registered,
then measured live on the unmodified 0.4.0 with 38 one-field
corruptions of the Chapala example: legacy silently scored **30/38**
(7 unnamed crashes, 1 refusal), **15 harmful** — `storm.lat=999`
read every segment WATCH (Al Mukalla OPEN_SHELTERS p_upper
0.5790 -> 0.0033, 0 kits), negative population silently cost Al
Mukalla its team, negative `shelter_capacity` produced -10,550 kits
for one segment and 12,650 for another, an advisory dated 30 days in
the future was clamped to age 0 and treated fresh, `teams=2.9`
truncated to 2 and `teams=True` meant 1 team, NaN wind scored as
extreme. 0.5.0 refuses **38/38 by field name**
(`InputContractError`, CLI exit 2, no sheet): wide physical ranges,
finite numbers only (no bool/string coercion), integer teams/kits,
duplicate segment names refused, timestamps need an explicit offset
and an advisory after `as_of` is refused; `gate_for(NaN)` no longer
falls through to WATCH. Clean payload gates/kits identical; headline
AUC/backtest declared unchanged, not re-run. Declared residuals:
unknown extra keys are ignored, ranges catch corruption not
meteorological implausibility. Reproduce:
`python3 scripts/input_contract_benchmark.py`
([docs/input-contract.json](docs/input-contract.json)).
Screenshot below is a PIL rendering of the real benchmark output,
labelled as such in the image.

![Input-contract benchmark: legacy vs 0.5.0 (PIL rendering of real benchmark output)](docs/screenshots/07-input-contract.png)

**0.4.0 — the model artifact is validated whole, or refused by
name.** The shipped `model.json` was loaded unvalidated: the features
list was never compared with the code, a missing `safety_kappa`
silently defaulted to 1.0 — removing the safety inflation without a
word — and the recurvature table and impact definition
(`horizon_h`/`impact_km`/`impact_kt`) were never checked.
Pre-registered, then measured with 26 one-field mutations of the
shipped artifact on the real highest-risk Chapala example segment
(Al Mukalla, Hadramaut; clean p=0.4400, p_upper=0.5790,
OPEN_SHELTERS); the legacy column was measured live with the
unmodified 0.3.0 code before the fix and is reproduced labelled
in-script: 0.3.0 silently scored **23/26** (3 unnamed crashes),
**6 harmful** — swapped stump left/right read the OPEN_SHELTERS
segment as WATCH (p_upper 0.0001), as did init=-20 (~0) and negative
lr (0.0016); missing `safety_kappa` dropped p_upper 0.5790 -> 0.4400
with no warning. 0.4.0 refuses **26/26 by field name**
(`ModelContractError`, CLI exit 3, no sheet): schema catches 23, the
embedded sha256 catches the 3 schema-valid-but-wrong values —
neither is claimed to do the other's job. The sheet now carries the
model fingerprint (`e7a1384f69cc3bb4`) and its as_of validity line,
so a stale sheet is distinguishable. Clean p/p_upper/gate are
identical; model values unchanged (label/trained_on/sha256 fields
added), headline AUC/backtest declared unchanged, not re-run.
Reproduce: `python3 scripts/artifact_integrity_benchmark.py`
([docs/artifact-integrity.json](docs/artifact-integrity.json)).
Screenshot below is a PIL rendering of the real benchmark output,
labelled as such in the image.

![Artifact-integrity benchmark: legacy vs 0.4.0 (PIL rendering of real benchmark output)](docs/screenshots/06-artifact-integrity.png)

**0.3.0 — shelter kits are not stranded by pallet flooring.** When
total need exceeded supply, each allocated segment's proportional
share was floored to a 50-kit pallet and the remainders dropped.
Over 1,250 preregistered scenario/supply combinations (Chapala
example needs, equal-need sets n=2..12, 200 seeded varied-need sets
disclosed as synthetic; supplies 100–8,000 below total need) that
stranded a median **25.0%** of supply (11.25% median on the 68
realistic Chapala + equal-need combinations), worst 100%, including
174 all-zero cases where every segment got 0 kits despite supply
>= 100; on the Chapala needs at supply 8,000 it stranded 150 kits
(1.875%). MARSA now apportions scarce kits by largest remainder,
keeping 50-kit pallets: exactly min(supply, total need) distributed
— 0 stranded in all 1,250 combinations — never over need, max
deviation from the exact proportional share 44.44 kits, unchanged
when supply covers need. Reproduce:
`python3 scripts/kits_apportionment_benchmark.py`
([docs/kits-apportionment.json](docs/kits-apportionment.json)).

**0.2.0 — missing motion is refused, not invented.** Heading and
speed were documented required but silently defaulted to
north/stationary when absent. Replaying 2,824 real IBTrACS
snapshots (2015+, 80,946 segment judgements) with the shipped
model: omitting heading flipped **35.6%** of segment gates,
dangerously downgraded **15.9%**, and downgraded 3,183
OPEN_SHELTERS judgements; omitting speed flipped 7.4%. The gate
now refuses a fix without `heading_deg`/`speed_kt` (explicit 0 —
north/stationary — is a real fact and is accepted). Reproduce:
`python3 scripts/missing_motion_benchmark.py --data-dir data`
([docs/missing-motion.json](docs/missing-motion.json)). Refusal
stops invented motion; it cannot make a wrong-but-present motion
vector safe.

## Quick start
    pip install .
    mawjgate assess examples/chapala-2015-10-31.json

Offline, zero runtime dependencies, Arabic control sheet on every
run. An advisory older than 12 hours is refused
(`STALE_ADVISORY`) — acting on a stale fix recalls boats into the
storm. WATCH never means safe; the official advisory always
overrides this tool.

## How it works
Per segment: P(damaging impact within 72 h) from auditable
gradient-boosted stumps (population is exposure, never a
feature), safety-inflated odds, cost-ratio gate
(PREPARE 0.04 / RECALL_BOATS 0.12 / OPEN_SHELTERS 0.30), then
**MARSA** (Margin-Aware Recall & Shelter Allocation, original
algorithm by Sharif Ahmed Mohammed Musaed AL-MAHMODI): equity
floor per district, lead-time feasibility margin, redundancy
decay for shared catchments, travel penalty. Segment ETA uses an
adapted CLIPER heading with basin/latitude recurvature drift,
measured before/after against plain persistence.

Docs: [algorithms](docs/algorithms.md) ·
[benchmarks](docs/benchmarks.md) ·
[prior art & market](docs/prior-art-and-market.md) ·
[operations & safety](docs/operations-and-safety.md) ·
[architecture](docs/architecture.md) ·
[CLI](docs/cli-reference.md) · [FAQ](docs/faq.md) ·
[scorecard](docs/scorecard-and-harsh-judge.md)

Reproduce: `python3 scripts/fetch_data.py --data-dir data &&
python3 scripts/train.py --data-dir data` (numpy only).
MIT licence. Built with AI assistance under the author's
direction; see docs/algorithms.md for the disclosure.
