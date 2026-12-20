"""Train MawjGate from scratch (numpy only) and write the auditable model.

Data: NOAA NCEI IBTrACS v04r01 since-1980 best tracks (public domain)
+ GeoNames cities15000 (CC BY 4.0) as coastal-segment exposure for
training/backtest candidates. Fetch with scripts/fetch_data.py.

Task: at daily snapshots of a named storm (wind >= 34 kt, within
1,500 km of land), for each candidate segment (city >= 15k people
within 900 km), predict damaging impact within 72 h = storm centre
within 150 km of the segment while wind >= 64 kt. Negatives are
hard-mined (20 nearest + 20 random per snapshot) with sampling
weights recorded; headline ranking is also reported on the full
candidate set of held-out snapshots. Validation: grouped-by-storm
5-fold, temporal holdout (train < 2015), leave-North-Indian-out
(the Arabian Sea basin), logistic + heuristic baselines, feature
ablations, adapted-CLIPER heading before/after, safety-kappa
calibration, and a MARSA allocation backtest on 2015+ snapshots
predicted by the pre-2015 model (fully out of sample).

Writes src/mawjgate/data/model.json + docs/evaluation.json.
Usage: python3 scripts/train.py --data-dir /path/to/data
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from mawjgate import features as F  # noqa: E402
from mawjgate.allocate import marsa_allocate  # noqa: E402

RNG = np.random.default_rng(20261220)
HORIZON_H = 72
IMPACT_KM = 150.0
IMPACT_KT = 64.0


def fnum(s):
    try:
        v = float(s)
        return v if v > -900 else None
    except Exception:
        return None


def load_storms(data_dir):
    storms = collections.defaultdict(list)
    path = os.path.join(data_dir, "ibtracs.since1980.csv")
    with open(path, encoding="utf-8") as fh:
        rdr = csv.DictReader(fh)
        next(rdr)  # units row
        for r in rdr:
            if r["TRACK_TYPE"].strip().lower() != "main":
                continue
            t = r["ISO_TIME"].strip()
            if len(t) < 16 or t[14:16] != "00" or int(t[11:13]) % 6:
                continue
            wind = fnum(r["USA_WIND"])
            if wind is None:
                wind = fnum(r["WMO_WIND"])
            lat, lon = fnum(r["LAT"]), fnum(r["LON"])
            if lat is None or lon is None:
                continue
            storms[r["SID"].strip()].append({
                "t": datetime.datetime.fromisoformat(t), "lat": lat,
                "lon": lon, "wind": wind,
                "pres": fnum(r["USA_PRES"]) or fnum(r["WMO_PRES"]),
                "d2l": fnum(r["DIST2LAND"]) or 9999.0,
                "speed_kt": fnum(r["STORM_SPEED"]) or 0.0,
                "dir": fnum(r["STORM_DIR"]) or 0.0,
                "basin": r["BASIN"].strip(),
                "season": int(float(r["SEASON"])),
                "name": r["NAME"].strip(), "nature": r["NATURE"].strip()})
    for v in storms.values():
        v.sort(key=lambda f: f["t"])
    return storms


def load_cities(data_dir):
    cities = []
    with open(os.path.join(data_dir, "cities15000.txt"),
              encoding="utf-8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < 15:
                continue
            cities.append({"name": p[1], "lat": float(p[4]),
                           "lon": float(p[5]), "country": p[8],
                           "pop": int(p[14] or 0)})
    return cities


class CityIndex:
    def __init__(self, cities):
        self.cities = cities
        self.lat = np.array([c["lat"] for c in cities])
        self.lon = np.array([c["lon"] for c in cities])
        self.grid = collections.defaultdict(list)
        for i, c in enumerate(cities):
            self.grid[(int(c["lat"] // 5), int(c["lon"] // 5))].append(i)

    def within(self, lat, lon, km):
        dlat = km / 111.0 + 1
        dlon = km / (111.0 * max(0.2, math.cos(math.radians(lat)))) + 1
        idx = []
        for a in range(int((lat - dlat) // 5), int((lat + dlat) // 5) + 1):
            for b in range(int((lon - dlon) // 5), int((lon + dlon) // 5) + 1):
                bb = ((b + 36) % 72) - 36
                idx.extend(self.grid.get((a, bb), []))
        if not idx:
            return np.array([], int), np.array([])
        idx = np.array(idx)
        p1, p2 = math.radians(lat), np.radians(self.lat[idx])
        dp = p2 - p1
        dl = np.radians((self.lon[idx] - lon + 540) % 360 - 180)
        h = np.sin(dp / 2) ** 2 + math.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
        d = 2 * 6371.0 * np.arcsin(np.minimum(1, np.sqrt(h)))
        keep = d <= km
        return idx[keep], d[keep]


# ---------- adapted CLIPER recurvature climatology ----------
def heading_of(a, b):
    return F.bearing_deg(a["lat"], a["lon"], b["lat"], b["lon"])


def recurvature_table(storms, max_season=None):
    sums = collections.defaultdict(lambda: [0.0, 0.0, 0])
    for fixes in storms.values():
        for i in range(len(fixes) - 8):
            a, b, c = fixes[i], fixes[i + 4], fixes[i + 8]
            if (a["wind"] or 0) < 34 or max_season and a["season"] > max_season:
                continue
            if (b["t"] - a["t"]).total_seconds() != 86400:
                continue
            if (c["t"] - b["t"]).total_seconds() != 86400:
                continue
            h1, h2 = heading_of(a, b), heading_of(b, c)
            dh = math.radians((h2 - h1 + 540) % 360 - 180)
            band = int(abs(b["lat"]) // 10) * 10
            hemi = "N" if b["lat"] >= 0 else "S"
            for key in (f"{b['basin']}|{hemi}{band}", f"ALL|{hemi}{band}"):
                s = sums[key]
                s[0] += math.sin(dh)
                s[1] += math.cos(dh)
                s[2] += 1
    table = {}
    for key, (ss, cc, n) in sums.items():
        if n >= 30:
            table[key] = round(math.degrees(math.atan2(ss / n, cc / n)), 3)
    return table


def cliper_before_after(storms, table):
    """72 h position error: plain persistence vs drift-adjusted."""
    errs_p, errs_a = [], []
    for fixes in storms.values():
        for i, a in enumerate(fixes):
            if a["season"] < 2015 or a["t"].hour != 0 or (a["wind"] or 0) < 34:
                continue
            j = i + 12
            if j >= len(fixes) or (fixes[j]["t"] - a["t"]).total_seconds() != 72 * 3600:
                continue
            if i < 4:
                continue
            h = heading_of(fixes[i - 4], a)
            speed = F.haversine_km(fixes[i - 4]["lat"], fixes[i - 4]["lon"],
                                   a["lat"], a["lon"]) / 24.0
            plat, plon = F.destination(a["lat"], a["lon"], h, speed * 72)
            drift = F.recurvature_deg_per_day(a["basin"], a["lat"], table)
            clat, clon, ch = a["lat"], a["lon"], h
            for _ in range(12):
                ch = (ch + drift * 0.25) % 360
                clat, clon = F.destination(clat, clon, ch, speed * 6)
            truth = fixes[j]
            errs_p.append(F.haversine_km(plat, plon, truth["lat"], truth["lon"]))
            errs_a.append(F.haversine_km(clat, clon, truth["lat"], truth["lon"]))
    return {"n": len(errs_p),
            "persistence_mean_km": float(np.mean(errs_p)),
            "persistence_median_km": float(np.median(errs_p)),
            "adapted_mean_km": float(np.mean(errs_a)),
            "adapted_median_km": float(np.median(errs_a))}


# ---------- dataset ----------
def build_rows(storms, index):
    rows, snapshots = [], []
    for sid, fixes in storms.items():
        fold = int(hashlib.md5(sid.encode()).hexdigest()[:8], 16) % 5
        for i, a in enumerate(fixes):
            if a["t"].hour != 0 or (a["wind"] or 0) < 34 or a["d2l"] > 1500:
                continue
            if a["nature"] not in ("TS", "SS"):
                continue
            cand_idx, cand_d = index.within(a["lat"], a["lon"], 900)
            if len(cand_idx) == 0:
                continue
            future = [f for f in fixes[i + 1:i + 13]
                      if (f["t"] - a["t"]).total_seconds() <= HORIZON_H * 3600
                      and (f["wind"] or 0) >= IMPACT_KT]
            impacted = np.zeros(len(cand_idx), bool)
            clat = index.lat[cand_idx]
            clon = index.lon[cand_idx]
            for f in future:
                p1 = math.radians(f["lat"])
                dp = np.radians(clat - f["lat"])
                dl = np.radians((clon - f["lon"] + 540) % 360 - 180)
                h = (np.sin(dp / 2) ** 2 + math.cos(p1)
                     * np.cos(np.radians(clat)) * np.sin(dl / 2) ** 2)
                d = 2 * 6371.0 * np.arcsin(np.minimum(1, np.sqrt(h)))
                impacted |= d <= IMPACT_KM
            wind24 = fixes[i - 4]["wind"] if i >= 4 else None
            storm_in = {"lat": a["lat"], "lon": a["lon"],
                        "wind_kt": a["wind"], "pres_mb": a["pres"],
                        "heading_deg": a["dir"], "speed_kt": a["speed_kt"],
                        "wind_24h_ago_kt": wind24,
                        "dist2land_km": a["d2l"],
                        "age_h": (a["t"] - fixes[0]["t"]).total_seconds() / 3600,
                        "basin": a["basin"]}
            snap = {"sid": sid, "season": a["season"], "basin": a["basin"],
                    "name": a["name"], "t": a["t"].isoformat(),
                    "wind": a["wind"], "cand_idx": cand_idx,
                    "impacted": impacted, "storm_in": storm_in,
                    "month": a["t"].month}
            snapshots.append(snap)
            pos = np.where(impacted)[0]
            neg = np.where(~impacted)[0]
            neg_sorted = neg[np.argsort(cand_d[neg])]
            keep_neg = list(neg_sorted[:20])
            rest = neg_sorted[20:]
            if len(rest):
                keep_neg += list(RNG.choice(rest, size=min(20, len(rest)),
                                             replace=False))
            w_neg = len(neg) / max(1, len(keep_neg))
            for k in list(pos) + keep_neg:
                city = index.cities[cand_idx[k]]
                feats, extras = F.derive(storm_in, city, a["t"].month)
                rows.append({
                    "x": [feats[name] for name in F.FEATURES],
                    "y": int(impacted[k]),
                    "w": 1.0 if impacted[k] else w_neg,
                    "fold": fold, "season": a["season"],
                    "basin": a["basin"], "sid": sid,
                    "snap": len(snapshots) - 1})
    return rows, snapshots


# ---------- metrics / models from scratch (numpy only) ----------
def auc(y, s):
    y = np.asarray(y)
    order = np.argsort(s)
    ranks = np.empty(len(s), float)
    sv = np.asarray(s)[order]
    _, inv, counts = np.unique(sv, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    starts = ends - counts
    avg_rank = (starts + 1 + ends) / 2.0
    ranks[order] = avg_rank[inv]
    pos, neg = y == 1, y == 0
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2)
                 / (pos.sum() * neg.sum()))


def ap(y, s):
    yy = np.asarray(y)[np.argsort(-np.asarray(s))]
    tp = np.cumsum(yy)
    return float(((tp / np.arange(1, len(yy) + 1)) * yy).sum() / yy.sum())


def metrics(y, p):
    return {"auc": auc(y, p), "ap": ap(y, p),
            "brier": float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))}


def train_stumps(X, y, w=None, n_trees=220, lr=0.07, bins=32, lam=1.0):
    w = np.ones(len(y)) if w is None else w
    edges = [np.unique(np.quantile(X[:, j], np.linspace(0, 1, bins + 1)[1:-1]))
             for j in range(X.shape[1])]
    Xb = np.column_stack([np.searchsorted(edges[j], X[:, j])
                          for j in range(X.shape[1])]).astype(np.int32)
    prev = float(np.average(y, weights=w))
    init = float(np.log(prev / (1 - prev)))
    score = np.full(len(y), init)
    stumps = []
    for _ in range(n_trees):
        p = 1 / (1 + np.exp(-score))
        g, h = w * (p - y), w * np.maximum(p * (1 - p), 1e-6)
        best = None
        for j in range(X.shape[1]):
            nb = len(edges[j]) + 1
            gs = np.bincount(Xb[:, j], weights=g, minlength=nb)
            hs = np.bincount(Xb[:, j], weights=h, minlength=nb)
            gl, hl = np.cumsum(gs)[:-1], np.cumsum(hs)[:-1]
            gr, hr = gs.sum() - gl, hs.sum() - hl
            gain = gl ** 2 / (hl + lam) + gr ** 2 / (hr + lam) \
                - gs.sum() ** 2 / (hs.sum() + lam)
            b = int(np.argmax(gain))
            if best is None or gain[b] > best[0]:
                best = (float(gain[b]), j, b, float(-gl[b] / (hl[b] + lam)),
                        float(-gr[b] / (hr[b] + lam)))
        _, j, b, left, right = best
        thr = float(edges[j][b]) if b < len(edges[j]) else float(X[:, j].max())
        stumps.append({"f": int(j), "thr": thr, "left": left, "right": right})
        score += lr * np.where(Xb[:, j] <= b, left, right)
    return {"init": init, "lr": lr, "stumps": stumps}


def predict_stumps(model, X):
    score = np.full(len(X), model["init"], float)
    for s in model["stumps"]:
        score += model["lr"] * np.where(X[:, s["f"]] <= s["thr"],
                                        s["left"], s["right"])
    return score


def train_logistic(X, y, iters=400, lr=0.5, l2=1e-4):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    w = np.zeros(X.shape[1])
    b = float(np.log(y.mean() / (1 - y.mean())))
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        w -= lr * (Z.T @ (p - y) / len(y) + l2 * w)
        b -= lr * float((p - y).mean())
    return w, b, mu, sd


def platt_fit(score, y, w=None):
    w = np.ones(len(y)) if w is None else w
    a, b = 1.0, 0.0
    for _ in range(300):
        p = 1 / (1 + np.exp(-(a * score + b)))
        a -= 0.5 * float(np.average((p - y) * score, weights=w))
        b -= 0.5 * float(np.average(p - y, weights=w))
    return a, b


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def odds_inflate(p, kappa):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    o = kappa * p / (1 - p)
    return o / (1 + o)


# ---------- MARSA backtest ----------
def marsa_backtest(snapshots, index, predict_fn, kappa):
    """2015+ snapshots, full candidate sets, 5 teams. Capture =
    share of impacted population in allocated segments."""
    totals = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    country_cap = collections.defaultdict(lambda: [0.0, 0.0])
    n_snap = 0
    for snap in snapshots:
        if snap["season"] < 2015 or snap["wind"] < 50:
            continue
        if not snap["impacted"].any():
            continue
        cand = list(range(len(snap["cand_idx"])))
        if len(cand) > 300:
            st = snap["storm_in"]
            dists = [(F.haversine_km(st["lat"], st["lon"],
                                     index.cities[snap["cand_idx"][k]]["lat"],
                                     index.cities[snap["cand_idx"][k]]["lon"]), k)
                     for k in cand]
            keep = {k for _, k in sorted(dists)[:300]}
            keep |= {k for k in cand if snap["impacted"][k]}
            cand = sorted(keep)
        feats_list, extras_list = [], []
        for k in cand:
            city = index.cities[snap["cand_idx"][k]]
            feats, extras = F.derive(snap["storm_in"], city, snap["month"])
            feats_list.append(feats)
            extras_list.append(extras)
        probs = predict_fn(feats_list)
        segs = []
        for pos, k in enumerate(cand):
            ci = snap["cand_idx"][k]
            city = index.cities[ci]
            extras = extras_list[pos]
            p = float(probs[pos])
            segs.append({**city, "district": city["country"],
                         "population": city["pop"], "boats": 0,
                         "shelter_capacity": city["pop"] * 0.10,
                         "vulnerability": 0.5, "travel_hours": 4.0,
                         "eta_h": extras["eta_h"],
                         "eta_adj_h": extras["eta_adj_h"],
                         "dist_km": extras["dist_km"],
                         "p": p, "p_value": p, "p_gate": float(odds_inflate(p, kappa)),
                         "impacted": bool(snap["impacted"][k])})
        impacted_pop = sum(s["population"] for s in segs if s["impacted"])
        impacted_n = sum(1 for s in segs if s["impacted"])
        if impacted_pop == 0:
            continue
        n_snap += 1

        def record(name, chosen):
            t = totals[name]
            t[0] += sum(s["population"] for s in chosen if s["impacted"])
            t[1] += impacted_pop
            t[2] += sum(1 for s in chosen if s["impacted"])
            t[3] += impacted_n
            if name == "marsa":
                for s in segs:
                    if s["impacted"]:
                        country_cap[s["country"]][1] += s["population"]
                for s in chosen:
                    if s["impacted"]:
                        country_cap[s["country"]][0] += s["population"]

        _, alloc, _ = marsa_allocate(segs, teams=5, shelter_kits=10 ** 9)
        record("marsa", [s for s in alloc if s["allocated"]])
        for name, kw in (("marsa_no_equity", {"use_equity": False}),
                         ("marsa_no_redundancy", {"use_redundancy": False}),
                         ("marsa_no_feasibility", {"use_feasibility": False}),
                         ("marsa_no_travel", {"use_travel": False})):
            _, alloc, _ = marsa_allocate(segs, teams=5,
                                         shelter_kits=10 ** 9, **kw)
            record(name, [s for s in alloc if s["allocated"]])
        record("prob_only", sorted(segs, key=lambda s: -s["p"])[:5])
        record("prob_x_pop", sorted(segs,
                                     key=lambda s: -s["p"] * s["population"])[:5])
        record("pop_only", sorted(segs, key=lambda s: -s["population"])[:5])
        record("nearest", sorted(segs, key=lambda s: s["dist_km"])[:5])
        record("random", list(RNG.choice(segs, size=min(5, len(segs)),
                                          replace=False)))
    out = {"snapshots": n_snap, "teams": 5}
    for name, (cp, tp, cn, tn) in totals.items():
        out[name] = {"impacted_pop_capture": cp / tp if tp else 0.0,
                     "impacted_segment_capture": cn / tn if tn else 0.0}
    worst = sorted(((c, v[0] / v[1]) for c, v in country_cap.items()
                    if v[1] >= 500000), key=lambda x: x[1])[:5]
    out["marsa_worst_country_capture"] = {c: v for c, v in worst}
    return out


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--data-dir", required=True)
    args = ap_.parse_args()
    storms = load_storms(args.data_dir)
    cities = load_cities(args.data_dir)
    index = CityIndex(cities)
    print(f"storms={len(storms)} cities={len(cities)}", flush=True)

    table_all = recurvature_table(storms)
    table_pre2015 = recurvature_table(storms, max_season=2014)
    cliper = cliper_before_after(storms, table_pre2015)
    print("cliper", cliper, flush=True)

    rows, snapshots = build_rows(storms, index)
    X = np.array([r["x"] for r in rows], float)
    y = np.array([r["y"] for r in rows], float)
    w = np.array([r["w"] for r in rows], float)
    fold = np.array([r["fold"] for r in rows])
    season = np.array([r["season"] for r in rows])
    basin = np.array([r["basin"] for r in rows])
    print(f"snapshots={len(snapshots)} rows={len(rows)} pos={int(y.sum())} "
          f"sampled_prev={y.mean():.4f} weighted_prev="
          f"{np.average(y, weights=w):.4f}", flush=True)

    # grouped-by-storm 5-fold OOF
    oof_score = np.zeros(len(y))
    for f in range(5):
        tr, te = fold != f, fold == f
        m = train_stumps(X[tr], y[tr], w[tr])
        oof_score[te] = predict_stumps(m, X[te])
        print(f"fold {f} done", flush=True)
    a, b = platt_fit(oof_score, y, w)
    oof_p = sigmoid(a * oof_score + b)
    grouped = metrics(y, oof_p)

    # safety kappa on OOF: WATCH (upper < 0.04) weighted realised <= 0.5%
    kappa = 1.0
    for k in np.concatenate([[1.0], np.arange(1.25, 40.1, 0.25)]):
        cleared = odds_inflate(oof_p, k) < 0.04
        rate = np.average(y[cleared], weights=w[cleared]) if cleared.any() else 0
        if rate <= 0.005:
            kappa = float(k)
            break
        kappa = float(k)
    cleared = odds_inflate(oof_p, kappa) < 0.04
    safety = {"kappa": kappa, "tolerance": 0.005,
              "cleared_share_weighted": float(np.average(cleared, weights=w)),
              "cleared_realised_weighted": float(
                  np.average(y[cleared], weights=w[cleared]))}
    print("grouped", grouped, "safety", safety, flush=True)

    # temporal holdout + baselines + ablations
    tr, te = season < 2015, season >= 2015
    m_temp = train_stumps(X[tr], y[tr], w[tr])
    a_t, b_t = platt_fit(predict_stumps(m_temp, X[tr]), y[tr], w[tr])
    p_temp = sigmoid(a_t * predict_stumps(m_temp, X[te]) + b_t)
    temporal = metrics(y[te], p_temp)
    wl, bl, mu, sd = train_logistic(X[tr], y[tr])
    p_log = sigmoid(((X[te] - mu) / sd) @ wl + bl)
    fi = {name: i for i, name in enumerate(F.FEATURES)}
    heur = (X[te, fi["wind_kt"]] / 100.0) * np.exp(-X[te, fi["seg_dist_km"]] / 300.0) \
        * (0.5 + 0.5 * np.clip(X[te, fi["alignment"]], 0, 1))
    baselines = {"logistic": metrics(y[te], p_log),
                 "heuristic_wind_distance_alignment": metrics(y[te], heur),
                 "prevalence": float(np.average(y[te], weights=w[te]))}
    groups = {
        "geometry": ["seg_dist_km", "alignment", "along_km", "cross_abs_km",
                     "eta_h", "min_dist_persist_km", "closing_kmh",
                     "wind_x_proximity", "lat_diff"],
        "intensity": ["wind_kt", "pres_mb", "wind_trend_24", "ri_24"],
        "context": ["speed_kmh", "abs_lat", "month", "dist2land_km", "age_h"],
    }
    ablations = {}
    for gname, cols in groups.items():
        keep = [i for i, n in enumerate(F.FEATURES) if n not in cols]
        mm = train_stumps(X[tr][:, keep], y[tr], w[tr])
        aa, bb = platt_fit(predict_stumps(mm, X[tr][:, keep]), y[tr], w[tr])
        pp = sigmoid(aa * predict_stumps(mm, X[te][:, keep]) + bb)
        ablations[f"without_{gname}"] = metrics(y[te], pp)
    print("temporal", temporal, baselines, ablations, flush=True)

    # leave-North-Indian-out (Arabian Sea basin)
    tr_ni, te_ni = basin != "NI", basin == "NI"
    m_ni = train_stumps(X[tr_ni], y[tr_ni], w[tr_ni])
    a_n, b_n = platt_fit(predict_stumps(m_ni, X[tr_ni]), y[tr_ni], w[tr_ni])
    p_ni = sigmoid(a_n * predict_stumps(m_ni, X[te_ni]) + b_n)
    leave_ni = metrics(y[te_ni], p_ni)
    print("leave-NI-out", leave_ni, flush=True)

    # full-candidate evaluation on held-out snapshots (temporal model)
    full_y, full_X = [], []
    held = [s for s in snapshots if s["season"] >= 2015][::3]
    for snap in held:
        for k, ci in enumerate(snap["cand_idx"]):
            city = index.cities[ci]
            feats, _ = F.derive(snap["storm_in"], city, snap["month"])
            full_X.append([feats[n] for n in F.FEATURES])
            full_y.append(int(snap["impacted"][k]))
    full_p = sigmoid(a_t * predict_stumps(m_temp, np.array(full_X, float)) + b_t)
    full_y = np.array(full_y)
    full_eval = metrics(full_y, full_p)
    full_eval["n"] = int(len(full_y))
    full_eval["prevalence"] = float(full_y.mean())
    bins = []
    for lo in (0, 0.01, 0.04, 0.12, 0.30, 0.60):
        hi = {0: 0.01, 0.01: 0.04, 0.04: 0.12, 0.12: 0.30,
              0.30: 0.60, 0.60: 1.01}[lo]
        m_ = (full_p >= lo) & (full_p < hi)
        if m_.sum():
            bins.append({"lo": lo, "hi": hi, "n": int(m_.sum()),
                         "mean_p": float(full_p[m_].mean()),
                         "realised": float(full_y[m_].mean())})
    full_eval["calibration_bins"] = bins
    print("full-candidate", full_eval, flush=True)

    def predict_temporal(feats_list):
        xv = np.array([[f[n] for n in F.FEATURES] for f in feats_list], float)
        return sigmoid(a_t * predict_stumps(m_temp, xv) + b_t)

    backtest = marsa_backtest(snapshots, index, predict_temporal, kappa)
    print("backtest", json.dumps(backtest, indent=1), flush=True)

    # final model on all data; Platt from OOF
    final = train_stumps(X, y, w)
    model = {**final, "platt": {"a": a, "b": b}, "safety_kappa": kappa,
             "recurvature_deg_day": table_all,
             "features": F.FEATURES, "horizon_h": HORIZON_H,
             "impact_km": IMPACT_KM, "impact_kt": IMPACT_KT}
    root = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(root, "src/mawjgate/data/model.json"), "w") as fh:
        json.dump(model, fh)
    evaluation = {
        "storms": len(storms), "snapshots": len(snapshots),
        "rows_sampled": int(len(y)), "positives": int(y.sum()),
        "weighted_prevalence": float(np.average(y, weights=w)),
        "grouped_by_storm_5fold": grouped, "safety": safety,
        "temporal_holdout_2015plus": temporal, "baselines_temporal": baselines,
        "ablations_temporal": ablations, "leave_north_indian_out": leave_ni,
        "full_candidate_2015plus": full_eval,
        "cliper_before_after": cliper, "marsa_backtest": backtest,
        "recurvature_table_entries": len(table_all),
    }
    with open(os.path.join(root, "docs/evaluation.json"), "w") as fh:
        json.dump(evaluation, fh, indent=2)
    print(json.dumps(evaluation, indent=2))


if __name__ == "__main__":
    main()
