"""CI gate benchmark: passing/regressed fixtures + refusals by name.

Writes docs/ci-gate.json. Run: PYTHONPATH=src python scripts/ci_gate_benchmark.py
"""
import copy
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "examples" / "ci-gate"


def run_gate(candidate):
    cmd = [sys.executable, "-m", "mawjgate", "gate",
           "--baseline", str(FIX / "baseline.json"),
           "--candidate", str(candidate)]
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main():
    sys.path.insert(0, str(ROOT / "src"))
    from mawjgate.gate import GateRefusal, compare_payloads

    baseline = json.loads((FIX / "baseline.json").read_text())
    results = {}
    for name in ("passing", "regressed"):
        candidate = json.loads((FIX / f"{name}.json").read_text())
        report = compare_payloads(baseline, candidate)
        code, _ = run_gate(FIX / f"{name}.json")
        results[name] = {"cli_exit": code, "passed": report["passed"],
                         "violations": report["violations"],
                         "baseline": report["baseline"],
                         "candidate": report["candidate"]}
    refusals = {}
    storm_mismatch = copy.deepcopy(baseline)
    storm_mismatch["storm"]["wind_kt"] = 60
    segment_mismatch = copy.deepcopy(baseline)
    segment_mismatch["segments"][0]["population"] = 1
    both_stale = copy.deepcopy(baseline)
    both_stale["advisory_time"] = "2015-10-30T00:00:00Z"
    stale_baseline = copy.deepcopy(both_stale)
    cases = {
        "storm_mismatch": (baseline, storm_mismatch),
        "segment_mismatch": (baseline, segment_mismatch),
        "both_stale": (stale_baseline, both_stale),
        "negative_threshold": None,
    }
    for name, pair in cases.items():
        try:
            if pair is None:
                compare_payloads(baseline, baseline,
                                 max_covered_drop_pp=-1)
            else:
                compare_payloads(pair[0], pair[1])
            refusals[name] = "NOT REFUSED"
        except GateRefusal as exc:
            refusals[name] = str(exc)
    code, out = run_gate(FIX / "does-not-exist.json")
    refusals["missing_file_cli"] = {"exit": code, "message": out}
    payload = {
        "benchmark": "mawjgate 0.6.0 CI cyclone-allocation gate",
        "fixture": "examples/ci-gate derived from the real Chapala "
                   "2015-10-31 example; passing identical to baseline "
                   "(4 teams/8000 kits), regressed 1 team/500 kits",
        "legacy_0_5_0": "gate invalid choice exit 2; assess exit 0 on "
                        "both baseline and regressed payloads "
                        "(measured live before building)",
        "results": results,
        "refusals": refusals,
        "residual": "policy gate over one storm scenario, operator "
                    "thresholds; passing does not prove field outcomes; "
                    "headline IBTrACS metrics unchanged, not re-run",
    }
    out = ROOT / "docs" / "ci-gate.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out}")
    for name, r in results.items():
        print(name, "cli_exit", r["cli_exit"], "passed", r["passed"])
        for v in r["violations"]:
            print("  -", v)
    print("refusals:", {k: (v["exit"] if isinstance(v, dict) else v[:60])
                         for k, v in refusals.items()})


if __name__ == "__main__":
    main()
