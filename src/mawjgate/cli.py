"""CLI: mawjgate assess input.json [--json] [--no-safety]

Input JSON: {"as_of": "2015-10-31T12:00:00Z",
"advisory_time": "2015-10-31T09:00:00Z", "teams": 6,
"shelter_kits": 4000, "action_hours": 12,
"storm": {"name", "lat", "lon", "wind_kt", "pres_mb"?,
"heading_deg", "speed_kt", "wind_24h_ago_kt"?, "dist2land_km"?,
"age_h"?, "basin"?},
"segments": [{"name", "district"?, "lat", "lon", "population",
"boats"?, "shelter_capacity"?, "vulnerability"?, "travel_hours"?}]}

An advisory older than 12 h is refused (STALE_ADVISORY): the gate
allocates nothing and tells the coordinator to get a fresh official
advisory. Acting on a stale fix is how boats get recalled into the
storm instead of away from it.
"""
import argparse
import datetime
import json
import sys

from .allocate import marsa_allocate
from .contracts import (InputContractError, strict_json_loads,
                        validate_payload)
from .features import derive
from .model import (ModelContractError, load_model,
                    model_fingerprint, predict_proba, safety_upper)
from .report import render

STALE_HOURS = 12.0



def assess(payload, use_safety=True):
    # 0.5.0 input contract: validate whole payload before scoring;
    # one corrupt field refuses by name instead of silently flipping
    # gates/allocation (docs/input-contract.json).
    as_of_in, advisory_in = validate_payload(payload)
    model = load_model()
    storm = payload["storm"]
    # Motion is part of the fix: heading/speed drive alignment, ETA
    # and closing speed. Defaulting a missing heading to north (or
    # speed to stationary) fabricated those features silently —
    # measured on 2015+ IBTrACS snapshots, omitting heading flipped
    # 35.6% of segment gates and dangerously downgraded 15.9%
    # (docs/missing-motion.json). Explicit 0 is a real fact (north /
    # stationary) and is accepted; missing is refused.
    for key in ("lat", "lon", "wind_kt", "heading_deg", "speed_kt"):
        if storm.get(key) is None:
            raise ValueError(f"storm.{key} is required — refusing to "
                             "judge segments without a fix")
    segments_in = payload["segments"]
    as_of = as_of_in or datetime.datetime.now(datetime.timezone.utc)
    advisory = advisory_in or as_of
    if advisory > as_of:
        raise InputContractError(
            "advisory_time: advisory is dated after as_of; a future "
            "advisory must never read as age 0 / fresh")
    age_h = (as_of - advisory).total_seconds() / 3600.0
    stale = age_h > STALE_HOURS

    judged = []
    for seg in segments_in:
        feats, extras = derive(storm, seg, as_of.month,
                               model.get("recurvature_deg_day"))
        p = predict_proba(feats, model)
        p_upper = safety_upper(p, model) if use_safety else p
        # Domain guard: training candidates were within 900 km.
        # Beyond that the model extrapolates, so gate and value are
        # capped at PREPARE level and the segment is flagged —
        # never an OPEN_SHELTERS order from out-of-domain geometry.
        out_of_domain = (extras["dist_km"] > 900.0
                         and extras["eta_adj_h"] > 72.0)
        p_gate = min(p_upper, 0.10) if out_of_domain else p_upper
        p_value = min(p, 0.005) if out_of_domain else p
        judged.append({**seg, "p_impact": p, "p_upper": p_upper,
                       "p_gate": p_gate, "p_value": p_value,
                       "out_of_domain": out_of_domain,
                       "dist_km": extras["dist_km"],
                       "eta_h": extras["eta_h"],
                       "eta_adj_h": extras["eta_adj_h"],
                       "features": feats})
    schedule, allocated, summary = marsa_allocate(
        judged, teams=payload.get("teams", 6),
        shelter_kits=payload.get("shelter_kits", 4000),
        action_hours=payload.get("action_hours", 12.0), stale=stale)
    return {"as_of": as_of.isoformat(), "advisory_age_h": age_h,
            "model_fingerprint": model_fingerprint(model),
            "storm": storm, "segments": allocated,
            "schedule": schedule, "summary": summary}


def _run_gate(args):
    from .gate import GateRefusal, compare_payloads
    payloads = {}
    for label, path in (("baseline", args.baseline),
                        ("candidate", args.candidate)):
        try:
            with open(path, "rb") as fh:
                # 0.8.0 text door: duplicate keys / NaN / overflow /
                # oversized / deep / invalid UTF-8 refused by name.
                payloads[label] = strict_json_loads(
                    fh.read(), source=f"{label} payload")
        except OSError as exc:
            print(f"mawjgate gate: cannot read {label} JSON: {exc}",
                  file=sys.stderr)
            return 3
        except InputContractError as exc:
            print(f"mawjgate gate: refusing {label} text: {exc}",
                  file=sys.stderr)
            return 3
    try:
        report = compare_payloads(
            payloads["baseline"], payloads["candidate"],
            max_covered_drop_pp=args.max_covered_drop_pp,
            max_worst_critical_drop_pp=args.max_worst_critical_drop_pp,
            max_uncovered_open_increase=args.max_uncovered_open_increase,
            max_uncovered_people_increase_pct=(
                args.max_uncovered_people_increase_pct))
    except GateRefusal as exc:
        print(f"mawjgate gate: REFUSED: {exc}", file=sys.stderr)
        return 3
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        b, c = report["baseline"], report["candidate"]
        print("MawjGate CI cyclone-allocation gate")
        print(f"  covered expected-people share: "
              f"{b['covered_share']:.1%} -> {c['covered_share']:.1%}")
        print(f"  worst critical district share: "
              f"{b['worst_critical_share']} -> "
              f"{c['worst_critical_share']}")
        print(f"  uncovered OPEN_SHELTERS: "
              f"{b['uncovered_open_shelters']} -> "
              f"{c['uncovered_open_shelters']}")
        print(f"  uncovered expected people: "
              f"{b['uncovered_expected_people']:,.0f} -> "
              f"{c['uncovered_expected_people']:,.0f}")
        if report["passed"]:
            print("GATE PASS: candidate does not leave more expected "
                  "exposure uncovered than baseline beyond thresholds.")
        else:
            print("GATE FAIL:")
            for v in report["violations"]:
                print(f"  - {v}")
    return 0 if report["passed"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mawjgate", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess", help="assess coastal segments from a JSON file")
    a.add_argument("input")
    a.add_argument("--json", action="store_true",
                   help="print JSON instead of the sheet")
    a.add_argument("--no-safety", action="store_true",
                   help="gate on raw probability instead of the safety upper bound")
    g = sub.add_parser(
        "gate", help="CI gate: fail when a candidate response payload "
                     "leaves more expected exposure uncovered than a "
                     "baseline payload for the same storm/segments")
    g.add_argument("--baseline", required=True)
    g.add_argument("--candidate", required=True)
    g.add_argument("--max-covered-drop-pp", type=float, default=2.0)
    g.add_argument("--max-worst-critical-drop-pp", type=float, default=2.0)
    g.add_argument("--max-uncovered-open-increase", type=int, default=0)
    g.add_argument("--max-uncovered-people-increase-pct", type=float,
                   default=2.0)
    g.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    if args.cmd == "gate":
        return _run_gate(args)
    try:
        with open(args.input, "rb") as fh:
            # 0.8.0 text door: duplicate keys / NaN / overflow /
            # oversized / deep / invalid UTF-8 refused by name.
            payload = strict_json_loads(fh.read(), source="input")
    except OSError as exc:
        print(f"mawjgate: cannot read input JSON: {exc}", file=sys.stderr)
        return 2
    except InputContractError as exc:
        print(f"mawjgate: refusing input text: {exc}", file=sys.stderr)
        return 2
    try:
        result = assess(payload, use_safety=not args.no_safety)
    except InputContractError as exc:
        print(f"mawjgate: {exc}", file=sys.stderr)
        return 2
    except ModelContractError as exc:
        # Named refusal (0.4.0): a malformed/corrupt model artifact
        # must never score segments — no sheet at all.
        print(f"mawjgate: invalid model artifact: {exc}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
