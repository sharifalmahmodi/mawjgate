"""CI cyclone-allocation gate (0.6.0; scenario identity hardened 0.7.0).

Compares a baseline and a candidate response payload for the SAME storm
and the SAME segments — only response config (teams / shelter_kits /
action_hours) may differ — and fails when the candidate leaves more
expected exposure uncovered than the baseline beyond declared
thresholds. Aggregate coverage can hide a district collapse, so the
worst critical district (a district containing an OPEN_SHELTERS
segment) and the uncovered OPEN_SHELTERS count are gated separately:
cutting teams until Socotra is uncovered must fail a pipeline by name,
not pass because total covered share still looks respectable.

This is a policy gate over one storm scenario with operator-chosen
thresholds. Passing it does not prove field outcomes; the official
advisory always overrides this tool.
"""

ELIGIBLE = ("OPEN_SHELTERS", "RECALL_BOATS", "PREPARE")
# 0.7.0: scenario identity is the whole payload minus the keys that
# may legitimately differ. Before 0.7.0 segment identity covered only
# name/district/lat/lon/population, so a candidate could rewrite
# vulnerability/boats/travel_hours/shelter_capacity — fields that
# drive segment value, allocation and kits — and be judged on an
# easier scenario than the baseline: on the Chapala fixture, cutting
# teams 4 -> 2 honestly failed, but the same cut with vulnerability
# zeroed on non-OPEN_SHELTERS segments passed at 100% covered /
# 0 uncovered (scripts/gate_identity_benchmark.py). An allowlist of
# differing keys cannot drift out of date when a field is added the
# way a denylist of identity fields did. advisory_time may differ:
# staleness is a candidate weakness judged as a violation, not a
# scenario change. as_of may not: it sets the assessment month
# feature and the scenario clock.
MAY_DIFFER = ("teams", "shelter_kits", "action_hours", "advisory_time")


class GateRefusal(ValueError):
    """Named refusal: the gate cannot judge these payloads (exit 3)."""


def _scenario(payload, label):
    if not isinstance(payload, dict):
        raise GateRefusal(f"{label}: payload must be a JSON object")
    storm = payload.get("storm")
    segments = payload.get("segments")
    if not isinstance(storm, dict) or not isinstance(segments, list) \
            or not segments:
        raise GateRefusal(
            f"{label}: payload needs a storm object and non-empty "
            "segments list")
    for seg in segments:
        if not isinstance(seg, dict):
            raise GateRefusal(f"{label}: every segment must be an object")
    return {k: v for k, v in payload.items() if k not in MAY_DIFFER}


def _diff_paths(a, b, path=""):
    """Differing leaf paths between two scenario structures."""
    if isinstance(a, dict) and isinstance(b, dict):
        paths = []
        for key in sorted(set(a) | set(b), key=str):
            child = f"{path}.{key}" if path else str(key)
            if key not in a or key not in b:
                paths.append(child)
            else:
                paths.extend(_diff_paths(a[key], b[key], child))
        return paths
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path} (length {len(a)} -> {len(b)})"]
        paths = []
        for i, (x, y) in enumerate(zip(a, b)):
            paths.extend(_diff_paths(x, y, f"{path}[{i}]"))
        return paths
    return [] if a == b else [path]


def _metrics(result):
    segs = result["segments"]
    eligible = [s for s in segs if s["gate"] in ELIGIBLE]
    total = sum(s["value"] for s in eligible)
    covered = sum(s["value"] for s in eligible if s["allocated"])
    critical_districts = {s.get("district", "-") for s in segs
                          if s["gate"] == "OPEN_SHELTERS"}
    worst_critical = None
    worst_name = None
    for district in sorted(critical_districts):
        d_elig = [s for s in eligible
                  if s.get("district", "-") == district]
        d_total = sum(s["value"] for s in d_elig)
        if d_total <= 0:
            continue
        share = sum(s["value"] for s in d_elig
                    if s["allocated"]) / d_total
        if worst_critical is None or share < worst_critical:
            worst_critical, worst_name = share, district
    return {
        "stale": bool(result["summary"]["stale"]),
        "eligible_segments": len(eligible),
        "covered_share": (covered / total) if total > 0 else 1.0,
        "worst_critical_district": worst_name,
        "worst_critical_share": worst_critical,
        "uncovered_open_shelters": sum(
            1 for s in segs
            if s["gate"] == "OPEN_SHELTERS" and not s["allocated"]),
        "uncovered_expected_people": float(
            result["summary"]["uncovered_expected_people"]),
        "teams": result["summary"]["teams"],
        "shelter_kits": result["summary"]["shelter_kits"],
    }


def compare_payloads(baseline, candidate, max_covered_drop_pp=2.0,
                     max_worst_critical_drop_pp=2.0,
                     max_uncovered_open_increase=0,
                     max_uncovered_people_increase_pct=2.0):
    """Return {passed, violations, baseline, candidate} or raise
    GateRefusal. Thresholds are operator policy, in percentage points
    unless named pct/count."""
    for name, value in (
            ("max_covered_drop_pp", max_covered_drop_pp),
            ("max_worst_critical_drop_pp", max_worst_critical_drop_pp),
            ("max_uncovered_people_increase_pct",
             max_uncovered_people_increase_pct)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or value != value or value in (float("inf"), float("-inf")) \
                or value < 0:
            raise GateRefusal(f"{name}: need a finite number >= 0, "
                              f"got {value!r}")
    if isinstance(max_uncovered_open_increase, bool) \
            or not isinstance(max_uncovered_open_increase, int) \
            or max_uncovered_open_increase < 0:
        raise GateRefusal("max_uncovered_open_increase: need an integer "
                          f">= 0, got {max_uncovered_open_increase!r}")
    b_scenario = _scenario(baseline, "baseline")
    c_scenario = _scenario(candidate, "candidate")
    if b_scenario != c_scenario:
        paths = _diff_paths(b_scenario, c_scenario)
        shown = ", ".join(paths[:8])
        if len(paths) > 8:
            shown += f", and {len(paths) - 8} more"
        raise GateRefusal(
            "scenario mismatch: baseline and candidate must describe "
            "the same storm, segments and as_of; only "
            "teams/shelter_kits/action_hours (and advisory_time, "
            f"judged for staleness) may differ — differing: {shown}")

    from .cli import assess  # lazy: cli imports this module
    try:
        b = _metrics(assess(baseline))
        c = _metrics(assess(candidate))
    except GateRefusal:
        raise
    except Exception as exc:  # contract/model refusals keep their name
        raise GateRefusal(f"assessment refused: {exc}") from exc
    if b["stale"] and c["stale"]:
        raise GateRefusal(
            "both payloads are STALE_ADVISORY: refusing to gate a "
            "decision on an old advisory — get a fresh official advisory")

    violations = []
    if c["stale"] and not b["stale"]:
        violations.append(
            "candidate is STALE_ADVISORY while baseline is fresh: the "
            "candidate allocates nothing")
    covered_drop_pp = (b["covered_share"] - c["covered_share"]) * 100.0
    if covered_drop_pp > max_covered_drop_pp:
        violations.append(
            f"covered expected-people share {b['covered_share']:.1%} -> "
            f"{c['covered_share']:.1%} (-{covered_drop_pp:.2f}pp > "
            f"{max_covered_drop_pp}pp allowed)")
    if b["worst_critical_share"] is not None \
            and c["worst_critical_share"] is not None:
        drop_pp = (b["worst_critical_share"]
                   - c["worst_critical_share"]) * 100.0
        if drop_pp > max_worst_critical_drop_pp:
            violations.append(
                f"worst critical district covered share "
                f"{b['worst_critical_share']:.1%} "
                f"({b['worst_critical_district']}) -> "
                f"{c['worst_critical_share']:.1%} "
                f"({c['worst_critical_district']}) (-{drop_pp:.2f}pp > "
                f"{max_worst_critical_drop_pp}pp allowed)")
    open_increase = (c["uncovered_open_shelters"]
                     - b["uncovered_open_shelters"])
    if open_increase > max_uncovered_open_increase:
        violations.append(
            f"uncovered OPEN_SHELTERS segments "
            f"{b['uncovered_open_shelters']} -> "
            f"{c['uncovered_open_shelters']} (+{open_increase} > "
            f"{max_uncovered_open_increase} allowed)")
    b_people = b["uncovered_expected_people"]
    c_people = c["uncovered_expected_people"]
    if b_people > 0:
        increase_pct = (c_people - b_people) / b_people * 100.0
        if increase_pct > max_uncovered_people_increase_pct:
            violations.append(
                f"uncovered expected people {b_people:,.0f} -> "
                f"{c_people:,.0f} (+{increase_pct:.1f}% > "
                f"{max_uncovered_people_increase_pct}% allowed)")
    elif c_people > 0:
        violations.append(
            f"uncovered expected people 0 -> {c_people:,.0f} "
            "(baseline uncovered nobody)")
    return {"passed": not violations, "violations": violations,
            "baseline": b, "candidate": c}
