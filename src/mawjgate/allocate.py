"""Gate + MARSA allocation.

MARSA — Margin-Aware Recall & Shelter Allocation, an original
algorithm by Sharif Ahmed Mohammed Musaed AL-MAHMODI (see
docs/algorithms.md for formulation, complexity and ablations).

It allocates scarce warden teams and shelter kits to coastal
segments to maximise expected protected people, where a segment's
value is discounted by (a) lead-time feasibility — an action that
cannot finish before the adjusted ETA protects only a fraction —
(b) redundancy — neighbouring segments share catchments, so the
second team nearby is worth less — and (c) travel time. An equity
floor first guarantees the best segment of each district a team
before pure efficiency takes over, because a purely efficient
allocation starves remote districts every single storm.

The gate never says "safe". WATCH means the safety-inflated
probability is below the cheapest action threshold; the official
advisory always overrides this tool.
"""
import math

from .contracts import InputContractError, validate_allocation
from .features import haversine_km

# Cost-ratio thresholds on the safety-inflated probability.
# Recall is cheap relative to a boat lost at sea; opening shelters
# is disruptive, so it demands more evidence. See
# docs/operations-and-safety.md for the declared cost table.
THRESHOLDS = {"OPEN_SHELTERS": 0.30, "RECALL_BOATS": 0.12,
              "PREPARE": 0.04}

GATE_AR = {
    "OPEN_SHELTERS": "افتح الملاجئ واستدعِ القوارب فورًا",
    "RECALL_BOATS": "استدعِ القوارب إلى الميناء الآن",
    "PREPARE": "استعد: جهّز الملاجئ والفرق وراقب النشرة",
    "WATCH": "راقب النشرات: هذا لا يعني الأمان",
    "STALE_ADVISORY": "النشرة قديمة: احصل على نشرة رسمية جديدة قبل أي قرار",
}


def gate_for(p_upper, stale=False):
    if (isinstance(p_upper, bool)
            or not isinstance(p_upper, (int, float))
            or not math.isfinite(p_upper) or not 0.0 <= p_upper <= 1.0):
        # NaN used to fall through every threshold to WATCH silently.
        raise InputContractError(
            f"p_gate: need a probability in [0, 1], got {p_upper!r}")
    if stale:
        return "STALE_ADVISORY"
    for name in ("OPEN_SHELTERS", "RECALL_BOATS", "PREPARE"):
        if p_upper >= THRESHOLDS[name]:
            return name
    return "WATCH"


def _exposed(seg):
    return float(seg.get("population") or 0) + 4.0 * float(seg.get("boats") or 0)


def _feasibility(seg, action_hours):
    eta = float(seg.get("eta_adj_h", seg.get("eta_h", 999.0)))
    need = action_hours + float(seg.get("travel_hours") or 0.0)
    if eta >= 900:
        return 0.7  # no closing ETA: partial credit, declared
    # A team that cannot finish still prepositions people and kits;
    # feasibility floors at 0.45 rather than pretending it is
    # worthless (v1 floor 0.15 measurably hurt capture; see
    # docs/benchmarks.md ablation history).
    return 0.45 + 0.55 * max(0.0, min(1.0, eta / max(need, 1.0)))


def _kits_needed(seg):
    pop = float(seg.get("population") or 0)
    cap = float(seg.get("shelter_capacity") or pop * 0.10)
    return int(math.ceil(min(cap, pop * 0.15) / 50.0) * 50)


def _apportion_kits(schedule, supply, total_need):
    """Largest-remainder apportionment of scarce shelter kits.

    Exact proportional shares are floored to 50-kit pallets, then the
    remaining full pallets go to the largest fractional remainders
    (tie: larger need, then larger segment value), capped at need,
    and a final partial pallet (< 50, when supply is not a multiple
    of 50) goes to the highest-remainder segment with room. The
    distributed total is exactly min(supply, total_need): pre-0.3.0
    the floored remainders were dropped, stranding kits — sometimes
    all of them — while need was uncovered (see
    docs/kits-apportionment.json). One segment may receive a
    non-multiple-of-50 count when supply itself is not a multiple
    of 50; stranding those kits is the defect being fixed.
    """
    if total_need <= supply:
        for s in schedule:
            s["kits"] = s["kits_needed"]
        return
    shares = [supply * s["kits_needed"] / total_need for s in schedule]
    alloc = [int(share // 50 * 50) for share in shares]
    remaining = int(supply) - sum(alloc)
    # remaining == sum of fractional remainders, so fewer than one
    # extra pallet per segment is ever distributed here.
    while remaining > 0:
        cands = [i for i, s in enumerate(schedule)
                 if alloc[i] < s["kits_needed"]]
        if not cands:
            break
        # Largest remaining deficit (exact share minus allocated):
        # full pallets first, then the final partial pallet. The
        # give is capped at the segment's need, so the total still
        # reaches min(supply, total_need) even at a cap.
        best = max(cands, key=lambda i: (shares[i] - alloc[i],
                                         schedule[i]["kits_needed"],
                                         schedule[i]["value"]))
        step = min(remaining, 50,
                   schedule[best]["kits_needed"] - alloc[best])
        alloc[best] += step
        remaining -= step
    for s, kits in zip(schedule, alloc):
        s["kits"] = kits


def marsa_allocate(segments, teams=6, shelter_kits=4000,
                   action_hours=12.0, stale=False,
                   use_equity=True, use_redundancy=True,
                   use_feasibility=True, use_travel=True):
    """segments: dicts with p_gate, population, boats, vulnerability,
    travel_hours, eta_adj_h, district, lat, lon. Returns
    (schedule, allocated_segments, summary)."""
    validate_allocation(segments, teams, shelter_kits, action_hours)
    segs = []
    for s in segments:
        s = dict(s)
        s["gate"] = gate_for(s["p_gate"], stale=stale)
        s["exposed"] = _exposed(s)
        s["feasibility"] = _feasibility(s, action_hours) if use_feasibility else 1.0
        travel_pen = 1.0 / (1.0 + 0.05 * float(s.get("travel_hours") or 0.0)) \
            if use_travel else 1.0
        s["value"] = (float(s.get("p_value", s["p_gate"])) * s["exposed"]
                      * float(s.get("vulnerability", 0.5))
                      * s["feasibility"] * travel_pen)
        s["kits_needed"] = _kits_needed(s)
        s["allocated"] = False
        s["kits"] = 0
        segs.append(s)

    schedule = []
    kits_left = int(shelter_kits)
    teams_left = int(teams)

    def marginal(seg):
        if not use_redundancy or not schedule:
            return seg["value"]
        overlap = 0.0
        for a in schedule:
            d = haversine_km(seg["lat"], seg["lon"], a["lat"], a["lon"])
            overlap = max(overlap, math.exp(-d / 100.0))
        return seg["value"] * (1.0 - 0.15 * overlap)

    def take(seg, phase):
        nonlocal teams_left
        seg["allocated"] = True
        seg["phase"] = phase
        teams_left -= 1
        schedule.append(seg)

    eligible = [s for s in segs if s["gate"] in
                ("OPEN_SHELTERS", "RECALL_BOATS", "PREPARE")]
    if not stale and teams_left > 0:
        if use_equity:
            # Bounded equity: at most a third of teams, and only for
            # districts whose best segment is worth at least 20% of
            # the global best — equity must not burn a team on a
            # negligible segment (v1 unbounded floor cost 3.5 points
            # of capture in the backtest; priced in benchmarks).
            floor_budget = max(1, math.ceil(teams / 3))
            best_by_district = {}
            for s in eligible:
                d = s.get("district", "-")
                if d not in best_by_district or s["value"] > best_by_district[d]["value"]:
                    best_by_district[d] = s
            global_best = max((s["value"] for s in eligible), default=0.0)
            for s in sorted(best_by_district.values(),
                            key=lambda x: -x["value"])[:floor_budget]:
                if s["value"] < 0.20 * global_best:
                    continue
                if teams_left <= 0:
                    break
                take(s, "equity-floor")
        while teams_left > 0:
            cands = [s for s in eligible if not s["allocated"]]
            if not cands:
                break
            best = max(cands, key=marginal)
            if marginal(best) <= 0:
                break
            take(best, "marginal")

    # Kits are distributed proportional to need among allocated
    # segments (capped at need), never first-come-all: a single
    # large segment must not starve the rest of shelter kits.
    # Largest-remainder apportionment keeps 50-kit pallets without
    # stranding the remainders (0.3.0; see _apportion_kits).
    total_need = sum(s["kits_needed"] for s in schedule)
    _apportion_kits(schedule, shelter_kits, total_need)
    for s in schedule:
        s["marginal_value"] = s["value"]
    kits_left = int(shelter_kits) - sum(s["kits"] for s in schedule)
    uncovered = [s for s in eligible if not s["allocated"]]
    summary = {
        "teams": int(teams), "teams_used": int(teams) - teams_left,
        "shelter_kits": int(shelter_kits),
        "kits_used": int(shelter_kits) - kits_left,
        "action_hours": action_hours, "stale": stale,
        "uncovered_expected_people": float(sum(s["value"] for s in uncovered)),
        "uncovered_segments": len(uncovered),
        "revisit": [{"name": s.get("name", "?"),
                     "district": s.get("district", "-"),
                     "gate": s["gate"],
                     "expected_uncovered_people": float(s["value"])}
                    for s in sorted(uncovered, key=lambda x: -x["value"])[:5]],
    }
    return schedule, segs, summary
