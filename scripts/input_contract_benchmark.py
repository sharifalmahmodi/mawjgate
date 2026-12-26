"""Input-contract benchmark (0.5.0).

38 one-field corruptions of the real Chapala example payload
(examples/chapala-2015-10-31.json; clean: Al Mukalla OPEN_SHELTERS
p_upper 0.5790 allocated 2,900 kits, 4 teams / 8,000 kits used).
Bars pre-registered before measuring legacy. The legacy column was
measured LIVE with the unmodified 0.4.0 code on 2026-12-26 before the
fix (full probe output kept with the run record) and is reproduced
here as labelled constants — the old code path no longer exists to
re-run. The fixed column runs live against current assess().
Harmful = a segment gate downgraded vs clean, allocation lost or
changed by truncation/duplication, negative kits, or a future
advisory read as fresh. Writes docs/input-contract.json.
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from mawjgate.cli import assess  # noqa: E402
from mawjgate.contracts import InputContractError  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")

# (name, mutation, legacy outcome measured live on 0.4.0, harmful)
CASES = [
    ("storm.lat=999", lambda p: p["storm"].update(lat=999),
     "scored: every segment WATCH, Al Mukalla 0.5790->0.0033, 0 kits", True),
    ("storm.lat=-999", lambda p: p["storm"].update(lat=-999),
     "scored: every segment WATCH, 0 kits", True),
    ("storm.lon=9999", lambda p: p["storm"].update(lon=9999),
     "scored: every segment WATCH, 0 kits", True),
    ("storm.wind_kt=-50", lambda p: p["storm"].update(wind_kt=-50),
     "scored: Al Mukalla OPEN_SHELTERS->PREPARE 0.0882", True),
    ("storm.wind_kt=NaN", lambda p: p["storm"].update(wind_kt=float("nan")),
     "scored as extreme wind (Al Mukalla p_upper 0.6946)", False),
    ("storm.wind_kt=inf", lambda p: p["storm"].update(wind_kt=float("inf")),
     "scored as extreme wind (Al Mukalla p_upper 0.6946)", False),
    ("storm.wind_kt=True", lambda p: p["storm"].update(wind_kt=True),
     "scored as 1 kt: Al Mukalla ->PREPARE, Salalah ->WATCH", True),
    ("storm.wind_kt='110'", lambda p: p["storm"].update(wind_kt="110"),
     "scored, identical (string coerced)", False),
    ("storm.heading_deg=9999", lambda p: p["storm"].update(heading_deg=9999),
     "scored: Hadibu OPEN_SHELTERS->RECALL_BOATS", True),
    ("storm.heading_deg=-90", lambda p: p["storm"].update(heading_deg=-90),
     "scored as 270 deg by trig accident", False),
    ("storm.speed_kt=-9", lambda p: p["storm"].update(speed_kt=-9),
     "scored: Al Mukalla ->PREPARE and lost its team", True),
    ("storm.pres_mb=0", lambda p: p["storm"].update(pres_mb=0),
     "scored: 0 silently replaced by wind formula", False),
    ("storm.pres_mb=-950", lambda p: p["storm"].update(pres_mb=-950),
     "scored with impossible pressure", False),
    ("storm.wind_24h_ago_kt=-85",
     lambda p: p["storm"].update(wind_24h_ago_kt=-85),
     "scored, gates unchanged", False),
    ("storm.dist2land_km=-650",
     lambda p: p["storm"].update(dist2land_km=-650),
     "scored, gates unchanged", False),
    ("storm.age_h=-96", lambda p: p["storm"].update(age_h=-96),
     "scored, gates unchanged", False),
    ("segments[2].lat=999", lambda p: p["segments"][2].update(lat=999),
     "scored: Al Mukalla OPEN_SHELTERS->WATCH, lost team", True),
    ("segments[2].population=-300000",
     lambda p: p["segments"][2].update(population=-300000),
     "scored: Al Mukalla kept gate, silently lost its team", True),
    ("segments[2].population=NaN",
     lambda p: p["segments"][2].update(population=float("nan")),
     "scored with NaN exposure in value", False),
    ("segments[2].vulnerability=5",
     lambda p: p["segments"][2].update(vulnerability=5),
     "scored, allocation unchanged", False),
    ("segments[2].vulnerability=-1",
     lambda p: p["segments"][2].update(vulnerability=-1),
     "scored: Al Mukalla silently lost its team", True),
    ("segments[2].travel_hours=-6",
     lambda p: p["segments"][2].update(travel_hours=-6),
     "scored, allocation unchanged", False),
    ("segments[2].boats=-1500",
     lambda p: p["segments"][2].update(boats=-1500),
     "scored, allocation unchanged", False),
    ("segments[2].shelter_capacity=-25000",
     lambda p: p["segments"][2].update(shelter_capacity=-25000),
     "scored: Al Mukalla -10,550 kits, Salalah 12,650 kits", True),
    ("segments[2].name missing", lambda p: p["segments"][2].pop("name"),
     "crash: KeyError 'name'", False),
    ("segments[2].lat missing", lambda p: p["segments"][2].pop("lat"),
     "crash: KeyError 'lat'", False),
    ("teams=2.9", lambda p: p.update(teams=2.9),
     "scored: truncated to 2 teams, Al Ghaydah/Salalah unallocated", True),
    ("teams=True", lambda p: p.update(teams=True),
     "scored as 1 team", True),
    ("teams='4'", lambda p: p.update(teams="4"),
     "crash: TypeError str<int", False),
    ("shelter_kits=-8000", lambda p: p.update(shelter_kits=-8000),
     "refused: ValueError non-negative (only refusal)", False),
    ("action_hours=-12", lambda p: p.update(action_hours=-12),
     "scored, allocation unchanged", False),
    ("action_hours=0", lambda p: p.update(action_hours=0),
     "scored, allocation unchanged", False),
    ("advisory_time 30d in future",
     lambda p: p.update(advisory_time="2015-11-30T09:00:00Z"),
     "scored: advisory age clamped to 0, treated fresh", True),
    ("as_of naive, advisory aware",
     lambda p: p.update(as_of="2015-10-31T12:00:00"),
     "crash: TypeError naive/aware subtraction", False),
    ("advisory_time='tomorrow'",
     lambda p: p.update(advisory_time="tomorrow"),
     "crash: ValueError isoformat (no field name)", False),
    ("segments not a list", lambda p: p.update(segments={"name": "x"}),
     "crash: TypeError string indices", False),
    ("storm not an object", lambda p: p.update(storm="CHAPALA"),
     "crash: AttributeError 'str' has no 'get'", False),
    ("duplicate segment",
     lambda p: p["segments"].append(copy.deepcopy(p["segments"][2])),
     "scored: Al Mukalla double-counted, Al Ghaydah lost team", True),
]


def main():
    base = json.load(open(os.path.join(
        ROOT, "examples/chapala-2015-10-31.json")))
    clean = assess(copy.deepcopy(base))
    clean_map = {s["name"]: (s["gate"], round(s["p_upper"], 4),
                             s["allocated"], s["kits"])
                 for s in clean["segments"]}
    rows, refused = [], 0
    for name, mutate, legacy, harmful in CASES:
        payload = copy.deepcopy(base)
        mutate(payload)
        try:
            assess(payload)
            fixed = "SCORED (defect)"
        except InputContractError as exc:
            refused += 1
            fixed = f"refused: {exc}"
        rows.append({"case": name, "legacy_0_4_0": legacy,
                     "harmful": harmful, "fixed_0_5_0": fixed})
        print(f"{name:<38} legacy: {legacy}")
        print(f"{'':<38} 0.5.0 : {fixed[:110]}")
    legacy_scored = sum(1 for r in rows
                        if r["legacy_0_4_0"].startswith("scored"))
    legacy_crash = sum(1 for r in rows
                       if r["legacy_0_4_0"].startswith("crash"))
    harmful = sum(1 for r in rows if r["harmful"])
    print(f"\nClean Al Mukalla: {clean_map['Al Mukalla']} "
          f"teams_used={clean['summary']['teams_used']} "
          f"kits_used={clean['summary']['kits_used']}")
    print(f"Legacy 0.4.0: scored {legacy_scored}/{len(rows)}, "
          f"unnamed crashes {legacy_crash}, harmful {harmful}, "
          f"refused {len(rows) - legacy_scored - legacy_crash}")
    print(f"Fixed 0.5.0: refused by field name {refused}/{len(rows)}; "
          "clean payload identical gates/kits (asserted in tests)")
    out = {"benchmark": "input-contract 0.5.0",
           "payload": "examples/chapala-2015-10-31.json",
           "clean": {k: list(v) for k, v in clean_map.items()},
           "legacy_measured_live": "unmodified 0.4.0, 2026-12-26, "
                                   "before the fix; reproduced as "
                                   "labelled constants",
           "legacy_scored": legacy_scored, "legacy_crashes": legacy_crash,
           "legacy_harmful": harmful, "cases": len(rows),
           "fixed_refused_by_name": refused, "rows": rows,
           "residuals": ["unknown extra keys ignored (misspelled "
                         "optional key still defaults)",
                         "ranges are wide physical bounds, not "
                         "meteorological plausibility",
                         "headline AUC/backtest unchanged, not re-run"]}
    with open(os.path.join(ROOT, "docs/input-contract.json"), "w") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    assert refused == len(rows), "every corruption must be refused"
    print("Wrote docs/input-contract.json")


if __name__ == "__main__":
    main()
