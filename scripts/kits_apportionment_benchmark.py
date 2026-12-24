#!/usr/bin/env python3
"""Reproduce docs/kits-apportionment.json: shelter kits stranded by
the pre-0.3.0 pallet flooring, and the largest-remainder fix.

Pre-0.3.0, when total kits_needed exceeded supply, each allocated
segment got int(supply * need / total_need // 50 * 50) — its exact
proportional share floored to a 50-kit pallet, remainders never
redistributed. Kits were stranded while need was uncovered, and when
every proportional share was under 50 every segment got zero.

This benchmark reimplements that legacy formula and compares it with
the shipped marsa_allocate() on constructed eligible segments whose
kits_needed equals a target need (verified per scenario; all segments
allocated, teams = segment count). Scenarios were fixed in advance
(preregistration, 2026-12-24): the Chapala example needs (real
anchor), equal-need sets n=2..12, and 200 seeded varied-need sets
(disclosed synthetic needs, supporting evidence only). Supplies:
100/200/400/1000/4000/8000. A combination counts only when
0 < supply < total_need; stranded = min(supply, total_need) -
distributed.

Usage: python3 scripts/kits_apportionment_benchmark.py
"""
import json
import math
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from mawjgate.allocate import marsa_allocate  # noqa: E402

SUPPLIES = [100, 200, 400, 1000, 4000, 8000]
CHAPALA_NEEDS = [8000, 6000, 25000, 30000, 8000, 40000]


def segments_for(needs):
    """Eligible segments whose kits_needed equals each target need:
    shelter_capacity = need and population large enough that
    min(capacity, 15% of population) is the capacity."""
    segs = []
    for i, need in enumerate(needs):
        segs.append({
            "name": "S%d" % i, "district": "D%d" % i,
            "lat": 12.0 + 0.7 * i, "lon": 45.0 + 1.3 * i,
            "population": need * 10, "boats": 0,
            "shelter_capacity": need,
            "vulnerability": 0.5 + 0.1 * (i % 5),
            "travel_hours": 4, "p_gate": 0.9, "eta_adj_h": 48.0})
    return segs


def legacy_kits(needs, supply):
    total = sum(needs)
    if total <= supply:
        return list(needs)
    return [int(supply * need / total // 50 * 50) for need in needs]


def fixed_kits(needs, supply):
    schedule, _, _ = marsa_allocate(
        segments_for(needs), teams=len(needs), shelter_kits=supply)
    assert len(schedule) == len(needs), "not every segment allocated"
    by_name = {s["name"]: s for s in schedule}
    got_needs = [by_name["S%d" % i]["kits_needed"]
                 for i in range(len(needs))]
    assert got_needs == list(needs), (got_needs, needs)
    return [by_name["S%d" % i]["kits"] for i in range(len(needs))]


def evaluate(family, needs_list):
    rows = []
    for needs in needs_list:
        total = sum(needs)
        for supply in SUPPLIES:
            if not 0 < supply < total:
                continue
            leg = legacy_kits(needs, supply)
            fix = fixed_kits(needs, supply)
            exact = [supply * n / total for n in needs]
            rows.append({
                "family": family, "needs": list(needs),
                "supply": supply, "total_need": total,
                "legacy_distributed": sum(leg),
                "legacy_stranded": supply - sum(leg),
                "legacy_stranded_share": (supply - sum(leg)) / supply,
                "legacy_all_zero": sum(leg) == 0,
                "fixed_distributed": sum(fix),
                "fixed_stranded": supply - sum(fix),
                "fixed_stranded_share": (supply - sum(fix)) / supply,
                "fixed_all_zero": sum(fix) == 0,
                "legacy_max_deviation": max(
                    abs(k - e) for k, e in zip(leg, exact)),
                "fixed_max_deviation": max(
                    abs(k - e) for k, e in zip(fix, exact)),
                "fixed_over_need": any(k > n for k, n in zip(fix, needs)),
            })
    return rows


def summarise(rows):
    def block(prefix):
        shares = [r[prefix + "_stranded_share"] for r in rows]
        return {
            "worst_stranded_share": round(max(shares), 6),
            "median_stranded_share": round(statistics.median(shares), 6),
            "worst_stranded_kits": max(r[prefix + "_stranded"]
                                       for r in rows),
            "all_zero_cases": sum(1 for r in rows
                                  if r[prefix + "_all_zero"]),
        }
    worst = max(rows, key=lambda r: r["legacy_stranded_share"])
    return {
        "combinations": len(rows),
        "legacy": block("legacy"),
        "fixed": block("fixed"),
        "fixed_max_fairness_deviation_kits": round(
            max(r["fixed_max_deviation"] for r in rows), 2),
        "legacy_max_fairness_deviation_kits": round(
            max(r["legacy_max_deviation"] for r in rows), 2),
        "fixed_over_need_cases": sum(1 for r in rows
                                     if r["fixed_over_need"]),
        "worst_legacy_case": {
            "needs": worst["needs"], "supply": worst["supply"],
            "total_need": worst["total_need"],
            "legacy_stranded": worst["legacy_stranded"],
            "legacy_stranded_share": round(
                worst["legacy_stranded_share"], 6)},
    }


def main():
    rng = random.Random(20261224)
    varied = []
    for _ in range(200):
        n = rng.randint(2, 12)
        needs = []
        for _ in range(n):
            raw = math.exp(rng.uniform(math.log(500), math.log(40000)))
            needs.append(max(500, round(raw / 50) * 50))
        varied.append(needs)

    families = {
        "chapala_example_needs": evaluate("chapala", [CHAPALA_NEEDS]),
        "equal_need_n2_to_12": evaluate(
            "equal", [[2000] * n for n in range(2, 13)]),
        "seeded_varied_synthetic": evaluate("varied", varied),
    }
    realistic = (families["chapala_example_needs"]
                 + families["equal_need_n2_to_12"])
    all_rows = realistic + families["seeded_varied_synthetic"]

    out = {
        "preregistration": "2026-12-24, written before measuring; "
                           "GO bars G1/G2 and fix bars F1-F5 as "
                           "declared there",
        "legacy_formula": "int(supply * need / total_need // 50 * 50) "
                          "per allocated segment, remainders dropped",
        "supplies": SUPPLIES,
        "counting_rule": "only 0 < supply < total_need; stranded = "
                         "supply - distributed",
        "chapala_needs": CHAPALA_NEEDS,
        "chapala_by_supply": [
            {"supply": r["supply"],
             "legacy_stranded": r["legacy_stranded"],
             "legacy_stranded_share": round(
                 r["legacy_stranded_share"], 6),
             "fixed_stranded": r["fixed_stranded"]}
            for r in families["chapala_example_needs"]],
        "families": {name: summarise(rows)
                     for name, rows in families.items()},
        "realistic_chapala_plus_equal": summarise(realistic),
        "overall": summarise(all_rows),
    }
    real = out["realistic_chapala_plus_equal"]
    out["go_bars"] = {
        "G1_legacy_strands_ge_10pct_in_realistic_scenario": {
            "tripped": real["legacy"]["worst_stranded_share"] >= 0.10,
            "worst_realistic_stranded_share":
                real["legacy"]["worst_stranded_share"]},
        "G2_legacy_all_zero_with_supply_ge_100_in_realistic_scenario": {
            "tripped": real["legacy"]["all_zero_cases"] > 0,
            "realistic_all_zero_cases": real["legacy"]["all_zero_cases"]},
    }
    out["fix_bars"] = {
        "F1_zero_stranded_when_supply_le_total_need":
            out["overall"]["fixed"]["worst_stranded_kits"] == 0,
        "F2_never_over_need_or_supply":
            out["overall"]["fixed_over_need_cases"] == 0
            and out["overall"]["fixed"]["worst_stranded_kits"] >= 0,
        "F3_max_fairness_deviation_le_50_kits":
            out["overall"]["fixed_max_fairness_deviation_kits"] <= 50,
    }

    here = os.path.dirname(__file__)
    path = os.path.join(here, "..", "docs", "kits-apportionment.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")

    o, r = out["overall"], real
    print("MawjGate kits apportionment: legacy flooring vs "
          "largest-remainder fix")
    print("combinations (supply < total need): %d overall, %d realistic"
          " (Chapala + equal-need)" % (o["combinations"],
                                       r["combinations"]))
    print("legacy: worst stranded %.1f%% of supply, median %.1f%%, "
          "worst %d kits, all-zero cases %d"
          % (100 * o["legacy"]["worst_stranded_share"],
             100 * o["legacy"]["median_stranded_share"],
             o["legacy"]["worst_stranded_kits"],
             o["legacy"]["all_zero_cases"]))
    print("legacy realistic: worst stranded %.1f%%, all-zero cases %d"
          % (100 * r["legacy"]["worst_stranded_share"],
             r["legacy"]["all_zero_cases"]))
    print("Chapala needs, supply 8000: legacy stranded %d kits (%.3f%%)"
          % (out["chapala_by_supply"][-1]["legacy_stranded"],
             100 * out["chapala_by_supply"][-1]["legacy_stranded_share"]))
    print("fixed: worst stranded %d kits, all-zero cases %d, "
          "max fairness deviation %.2f kits"
          % (o["fixed"]["worst_stranded_kits"],
             o["fixed"]["all_zero_cases"],
             o["fixed_max_fairness_deviation_kits"]))
    print("GO G1 (>=10%% stranded, realistic): %s   "
          "G2 (all-zero, realistic): %s"
          % (out["go_bars"]["G1_legacy_strands_ge_10pct_in_realistic_scenario"]["tripped"],
             out["go_bars"]["G2_legacy_all_zero_with_supply_ge_100_in_realistic_scenario"]["tripped"]))
    print("wrote docs/kits-apportionment.json")


if __name__ == "__main__":
    main()
