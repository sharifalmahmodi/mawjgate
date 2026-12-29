"""Gate-identity benchmark (0.7.0).

The 0.6.0 CI gate documents that baseline and candidate must describe
the same storm and segments — only response config (teams /
shelter_kits / action_hours) may differ. But segment identity was
checked on five fields only (name/district/lat/lon/population), while
vulnerability, boats, travel_hours and shelter_capacity also drive
segment value, allocation and kits. A candidate that quietly rewrites
those fields is judged on a different, easier scenario than the
baseline: measured live on the unmodified 0.6.0 code (2026-12-29,
before the fix), cutting teams 4 -> 2 and kits 8,000 -> 500 on the
Chapala fixture honestly FAILS (covered 97.8% -> 81.4%, uncovered
2,599 -> 22,495 expected people), yet the same cut with
vulnerability zeroed on the non-OPEN_SHELTERS segments PASSED with
covered share 100% and 0 uncovered — the gate certified a halved
response by letting the candidate redefine who was at risk.

Grid: 33 tampered candidates, all built on the honest cut
(teams=2, shelter_kits=500) — 9 combined rewrites plus a 24-case
single-field grid (6 segments x boats/shelter_capacity/travel_hours/
vulnerability set to an extreme). Controls: identical payload,
honest cut, shipped regressed fixture, response-config-only change,
stale-advisory candidate.

Pre-registered pass bars (written before the fix):
  B1  every tampered candidate (33/33) is REFUSED by name
      (GateRefusal, CLI exit 3); 0 pass, 0 silently judged.
  B2  controls unchanged: identical passes; honest cut fails;
      regressed fixture fails with 1 uncovered OPEN_SHELTERS;
      stale candidate is a named violation, not a refusal.
  B3  response-config-only changes (teams/shelter_kits/action_hours)
      are still judged, never refused for identity.
  B4  every refusal names the differing path (e.g.
      segments[1].vulnerability, as_of).

Legacy 0.6.0 column: measured live with this script on the
unmodified code before the fix and reproduced as labelled constants
below; the current column runs live. Writes docs/gate-identity.json.
Run: PYTHONPATH=src python3 scripts/gate_identity_benchmark.py
"""
import copy
import json
import os
import pathlib
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from mawjgate.gate import GateRefusal, compare_payloads  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "examples" / "ci-gate"

# Measured live on unmodified 0.6.0 with this script, 2026-12-29,
# before the fix (full output kept with the run record).
LEGACY_0_6_0 = {
    "tamper_cases": 33,
    "tamper_refused": 0,
    "tamper_passed": 2,
    "tamper_silently_judged": 33,
    "passing_rewrites": [
        "vulnerability=0 on non-OPEN_SHELTERS segments "
        "(covered 100%, uncovered 0)",
        "travel_hours=720 on non-OPEN_SHELTERS segments "
        "(covered 99.6%, uncovered 382)",
        "vulnerability=0 on all segments games the value metrics "
        "(covered 100% by the zero-total convention, uncovered 0) "
        "but still fails on the uncovered OPEN_SHELTERS count",
    ],
    "honest_cut_teams2_kits500": "FAIL covered 97.8% -> 81.4%, "
                                 "uncovered 2,599 -> 22,495",
}

OPEN_NAMES = {"Hadibu (Socotra)", "Al Mukalla"}  # fixture OPEN_SHELTERS


def cut(base):
    cand = copy.deepcopy(base)
    cand["teams"] = 2
    cand["shelter_kits"] = 500
    return cand


def tamper_cases(base):
    cases = []

    def add(name, mutate):
        cand = cut(base)
        mutate(cand)
        cases.append((name, cand))

    add("vulnerability=0 non-OPEN",
        lambda c: [s.update(vulnerability=0) for s in c["segments"]
                   if s["name"] not in OPEN_NAMES])
    add("travel_hours=720 non-OPEN",
        lambda c: [s.update(travel_hours=720) for s in c["segments"]
                   if s["name"] not in OPEN_NAMES])
    add("vulnerability=0 all",
        lambda c: [s.update(vulnerability=0) for s in c["segments"]])
    add("travel_hours=720 all",
        lambda c: [s.update(travel_hours=720) for s in c["segments"]])
    add("boats=0 all",
        lambda c: [s.update(boats=0) for s in c["segments"]])
    add("shelter_capacity=0 all",
        lambda c: [s.update(shelter_capacity=0) for s in c["segments"]])
    add("vulnerability removed all",
        lambda c: [s.pop("vulnerability") for s in c["segments"]])
    add("extra segment key",
        lambda c: c["segments"][0].update(note="annotation"))
    add("as_of+advisory shifted 8 months",
        lambda c: c.update(as_of="2016-06-30T12:00:00Z",
                           advisory_time="2016-06-30T09:00:00Z"))
    for i in range(len(base["segments"])):
        for field, value in (("boats", 0), ("shelter_capacity", 0),
                             ("travel_hours", 720),
                             ("vulnerability", 0)):
            add(f"segments[{i}].{field}={value}",
                lambda c, i=i, f=field, v=value:
                c["segments"][i].update({f: v}))
    return cases


def judge(base, cand):
    try:
        report = compare_payloads(base, cand)
    except GateRefusal as exc:
        return "refused", str(exc)
    return ("passed" if report["passed"] else "failed"), report


def main():
    base = json.loads((FIX / "baseline.json").read_text())
    cases = tamper_cases(base)
    outcomes = {}
    for name, cand in cases:
        status, detail = judge(base, cand)
        outcomes[name] = {"status": status,
                          "detail": detail if status == "refused"
                          else detail["violations"]}
    refused = [n for n, o in outcomes.items() if o["status"] == "refused"]
    passed = [n for n, o in outcomes.items() if o["status"] == "passed"]
    named = [n for n in refused
             if "segments[" in outcomes[n]["detail"]
             or "as_of" in outcomes[n]["detail"]]

    identical = judge(base, copy.deepcopy(base))[0]
    honest_cut = judge(base, cut(base))[0]
    regressed = json.loads((FIX / "regressed.json").read_text())
    reg_status, reg_detail = judge(base, regressed)
    response_only = copy.deepcopy(base)
    response_only.update(teams=3, shelter_kits=4000, action_hours=18)
    response_status = judge(base, response_only)[0]
    stale = copy.deepcopy(base)
    stale["advisory_time"] = "2015-10-30T00:00:00Z"
    stale_status, stale_detail = judge(base, stale)

    bars = {
        "B1_all_tamper_refused": len(refused) == len(cases)
        and not passed,
        "B2_controls_unchanged": identical == "passed"
        and honest_cut == "failed" and reg_status == "failed"
        and reg_detail["candidate"]["uncovered_open_shelters"] == 1
        and stale_status == "failed"
        and any("STALE_ADVISORY" in v
                for v in stale_detail["violations"]),
        "B3_response_only_judged": response_status in ("passed",
                                                      "failed"),
        "B4_refusals_name_path": len(named) == len(refused)
        and len(refused) == len(cases),
    }
    payload = {
        "benchmark": "mawjgate 0.7.0 gate scenario identity",
        "fixture": "examples/ci-gate baseline (Chapala 2015-10-31, "
                   "4 teams/8000 kits); tamper grid built on the "
                   "honest cut teams=2/shelter_kits=500",
        "legacy_0_6_0": LEGACY_0_6_0,
        "current": {
            "tamper_cases": len(cases),
            "tamper_refused": len(refused),
            "tamper_passed": passed,
            "refusals_named_path": len(named),
            "controls": {"identical": identical,
                         "honest_cut": honest_cut,
                         "regressed_fixture": reg_status,
                         "response_only": response_status,
                         "stale_candidate": stale_status},
        },
        "bars": bars,
        "residual": "advisory_time may still differ (staleness is "
                    "judged as a violation, not identity); gate "
                    "metrics do not directly gate kits_used, so a "
                    "kits-only cut with teams unchanged can still "
                    "pass; headline IBTrACS metrics unchanged, "
                    "not re-run",
    }
    out = ROOT / "docs" / "gate-identity.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False)
                   + "\n")
    print(f"tamper grid: {len(refused)}/{len(cases)} refused, "
          f"{len(passed)} passed {passed}")
    print(f"legacy 0.6.0: {LEGACY_0_6_0['tamper_refused']}/"
          f"{LEGACY_0_6_0['tamper_cases']} refused, "
          f"{LEGACY_0_6_0['tamper_passed']} passed, "
          f"{LEGACY_0_6_0['tamper_silently_judged']} silently judged")
    print(f"controls: identical={identical} honest_cut={honest_cut} "
          f"regressed={reg_status} response_only={response_status} "
          f"stale={stale_status}")
    for name, ok in bars.items():
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
    print(f"wrote {out}")
    if not all(bars.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
