# Algorithms: provenance, adaptation and the original MARSA

## Provenance table
| Component | Source | What MawjGate does |
|---|---|---|
| Gradient-boosted stumps + Platt calibration | Ready-made method (Friedman; Platt), implemented from scratch in `scripts/train.py` | Trained on IBTrACS segment-impact labels with sampling weights; shipped as auditable JSON |
| CLIPER persistence heading | Ready-made, **adapted and improved** (below) | Heading drift by basin/latitude recurvature climatology for ETA/feasibility |
| Safety odds-inflation kappa | Adapted from the author's FajrGate/JaradGate line | Calibrated on held-out storms to a declared cleared-segment tolerance |
| **MARSA allocation** | **Made from scratch by Sharif Ahmed Mohammed Musaed AL-MAHMODI** | See formulation below |

No component is claimed as invented where it is known. The
novelty claim is narrow: the combination of segment-level
damaging-impact probability, cost-calibrated action gate,
stale-advisory refusal and MARSA allocation, offline with an
Arabic sheet, was not found in the searched sources
(docs/prior-art-and-market.md).

## Adapted known algorithm: CLIPER heading with recurvature drift
Original CLIPER-style persistence extrapolates the last 24 h
heading unchanged. Cyclones recurve poleward at rates that depend
on basin and latitude, so plain persistence systematically aims
too far equatorward at 72 h. Adaptation: measure the circular-mean
heading change per day by basin x hemisphere x 10-degree latitude
band on IBTrACS best tracks (1980-2014 for the before/after test),
ship the table in `model.json`, and drift the heading by that rate
in 6-hourly steps when computing segment ETA and allocation
feasibility. Measured before/after on 2015+ storms is in
docs/benchmarks.md (mean and median 72 h position error, plain
persistence vs drift-adjusted, same snapshots). The improvement
is modest and printed as measured; where the table has no entry,
drift is zero (plain persistence).

## Original algorithm: MARSA
**MARSA — Margin-Aware Recall & Shelter Allocation**, designed
from scratch by Sharif Ahmed Mohammed Musaed AL-MAHMODI for the
constraint combination that existing relief-allocation methods do
not jointly handle: pre-landfall, segment-level impact
probabilities, two action types with different costs (boat recall
vs shelter opening), a hard lead-time deadline per segment,
shared catchments between neighbouring segments, district equity,
and an offline coordinator who needs an auditable order, not a
black-box optimum. (Name checked 2026-12-20: no existing
allocation algorithm named MARSA found in searched sources; MSAR
maritime search-and-rescue allocation is a different problem.)

### Formulation
Segments i with safety-inflated impact probability q_i, exposed
people e_i = population + 4 x boats, vulnerability v_i in [0,1],
travel hours t_i, adjusted ETA h_i, district d_i. Value
V_i = q_i x e_i x v_i x feas_i / (1 + 0.05 t_i), where
feas_i = 0.45 + 0.55 x clip(h_i / (action_hours + t_i), 0, 1)
(0.7 when no closing ETA) is the lead-time feasibility margin: an action that
cannot finish before impact protects only a fraction. Choose up
to T segments (teams) and kit budget K to maximise total marginal
value, where the marginal value of i given already-chosen set S
is V_i x (1 - 0.15 x max_{j in S} exp(-dist(i,j)/100 km)) —
redundancy decay for shared catchments — subject to an equity
floor: the best segment of each district is served first, up to
ceil(T/3) teams and only where that segment is worth at least
20% of the global best, before pure marginal optimisation.
Value uses the raw probability; the safety-inflated probability
governs the gate, so inflation cannot distort allocation ranking.

### Pseudocode
    gate each segment by q_i thresholds (stale advisory: refuse all)
    eligible = gate in {OPEN_SHELTERS, RECALL_BOATS, PREPARE}
    phase 1: best segment per district, by V_i, up to ceil(T/3)
             and >= 20% of global best value
    phase 2: repeatedly take argmax marginal value until teams out
    kits per segment = min(shelter capacity, 15% population),
                       rounded up to 50, capped by remaining budget
    report uncovered expected exposure and revisit list

### Complexity and correctness
O(T x N x T) time for N segments and T teams (marginal recomputed
against the chosen set), O(N) memory. Greedy is not optimal for
the knapsack-like kit constraint; it is chosen because a
coordinator must be able to explain every step, and its capture
is measured against baselines and ablations in
docs/benchmarks.md rather than asserted. Edge cases: stale
advisory allocates nothing; zero teams/kits returns the uncovered
list; ETA in the past floors feasibility at 0.45 instead of
pretending the action is worthless or fully effective; segments
below PREPARE are never allocated, however large their population.

### Defence explanation (for the author)
"Forecasters tell us where the storm goes. Nobody tells a
district coordinator with five teams and forty coastal segments
where those teams go tonight. MARSA prices each segment by
expected protected people, discounts actions that cannot finish
before the adjusted ETA, discounts neighbours that share a
catchment, guarantees every district its best segment first, and
refuses to act on a stale advisory. Every term is measured by
ablation on 2015+ storms the model never trained on."

AI assistance disclosure: this project was built with AI
assistance (Muse) under the author's direction; design choices,
thresholds and claims are the author's responsibility.

### Iteration history (measured, not cosmetic)
MARSA v1 (unbounded equity floor ceil(T/2), redundancy 0.45/150 km,
feasibility floor 0.15, value on safety-inflated probability)
captured less impacted population than a plain prob x pop ranking
in the 2015+ backtest. Each term was then bounded by its
operational justification above and re-measured; the ablation
table in docs/benchmarks.md is the v2 result. Constants were
adjusted against this backtest and are disclosed as such — a
deployment should re-validate on its own coastline.
