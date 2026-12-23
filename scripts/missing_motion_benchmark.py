#!/usr/bin/env python3
"""Reproduce docs/missing-motion.json: what 0.1.0's silent motion
defaults did to segment gates.

0.1.0 documented heading_deg/speed_kt as required but substituted
north/stationary when they were missing. This benchmark replays
real IBTrACS snapshots (2015+, daily 00 UTC, wind >= 34 kt, nature
TS/SS, 0 < DIST2LAND <= 1500 km — the training candidate rule)
against GeoNames cities within 900 km (nearest 40 per snapshot)
with the shipped model + safety kappa, comparing true motion vs
heading omitted, speed omitted, and both omitted.

Usage: python3 scripts/missing_motion_benchmark.py --data-dir data
Data: scripts/fetch_data.py (IBTrACS public domain, GeoNames CC BY).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import train as T  # noqa: E402
from mawjgate.allocate import gate_for  # noqa: E402
from mawjgate.features import derive  # noqa: E402
from mawjgate.model import load_model, predict_proba, safety_upper  # noqa: E402

ORDER = {"WATCH": 0, "PREPARE": 1, "RECALL_BOATS": 2,
         "OPEN_SHELTERS": 3}
VARIANTS = ["no_heading", "no_speed", "no_both"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()
    storms = T.load_storms(args.data_dir)
    cities = T.load_cities(args.data_dir)
    index = T.CityIndex(cities)
    model = load_model()
    agg = {v: {"n": 0, "absdp": 0.0, "flips": 0, "danger": 0,
               "open_down": 0, "snap_flip": 0} for v in VARIANTS}
    snaps = 0
    for fixes in storms.values():
        for i, a in enumerate(fixes):
            if (a["season"] < 2015 or a["t"].hour != 0
                    or (a["wind"] or 0) < 34
                    or a["nature"] not in ("TS", "SS")
                    or not (0 < a["d2l"] <= 1500)):
                continue
            cand_idx, cand_d = index.within(a["lat"], a["lon"], 900)
            if len(cand_idx) == 0:
                continue
            storm = {
                "lat": a["lat"], "lon": a["lon"], "wind_kt": a["wind"],
                "pres_mb": a["pres"], "heading_deg": a["dir"],
                "speed_kt": a["speed_kt"],
                "wind_24h_ago_kt": fixes[i - 4]["wind"] if i >= 4 else None,
                "dist2land_km": a["d2l"],
                "age_h": (a["t"] - fixes[0]["t"]).total_seconds() / 3600,
                "basin": a["basin"]}
            snaps += 1
            flipped = {v: False for v in VARIANTS}
            for k in cand_d.argsort()[:40]:
                city = cities[cand_idx[k]]
                seg = {"lat": city["lat"], "lon": city["lon"]}
                feats, _ = derive(storm, seg, a["t"].month,
                                  model.get("recurvature_deg_day"))
                p_true = safety_upper(predict_proba(feats, model), model)
                g_true = gate_for(p_true)
                for v in VARIANTS:
                    s2 = dict(storm)
                    if v in ("no_heading", "no_both"):
                        s2.pop("heading_deg")
                    if v in ("no_speed", "no_both"):
                        s2.pop("speed_kt")
                    f2, _ = derive(s2, seg, a["t"].month,
                                   model.get("recurvature_deg_day"))
                    p2 = safety_upper(predict_proba(f2, model), model)
                    g2 = gate_for(p2)
                    A = agg[v]
                    A["n"] += 1
                    A["absdp"] += abs(p2 - p_true)
                    if g2 != g_true:
                        A["flips"] += 1
                        flipped[v] = True
                    if ORDER[g_true] >= 1 and ORDER[g2] < ORDER[g_true]:
                        A["danger"] += 1
                    if g_true == "OPEN_SHELTERS" and ORDER[g2] < 3:
                        A["open_down"] += 1
            for v in VARIANTS:
                if flipped[v]:
                    agg[v]["snap_flip"] += 1
    out = {"snapshots": snaps,
           "rule": "2015+ daily 00UTC, wind>=34kt, TS/SS, "
                   "0<DIST2LAND<=1500km, nearest 40 cities <=900km, "
                   "shipped model + safety kappa, gate on p_upper"}
    for v, A in agg.items():
        out[v] = {"n": A["n"],
                  "mean_abs_dp": round(A["absdp"] / A["n"], 4),
                  "gate_flip_rate": round(A["flips"] / A["n"], 4),
                  "dangerous_downgrade_rate": round(A["danger"] / A["n"], 4),
                  "open_shelters_downgraded": A["open_down"],
                  "snapshot_flip_share": round(A["snap_flip"] / snaps, 4)}
    here = os.path.dirname(__file__)
    path = os.path.join(here, "..", "docs", "missing-motion.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
