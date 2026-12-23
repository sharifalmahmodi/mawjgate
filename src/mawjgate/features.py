"""Feature derivation for one storm fix x one coastal segment.

The model predicts P(damaging impact on this segment within 72 h),
where damaging impact in training (scripts/train.py, IBTrACS best
tracks) is: the storm centre comes within 150 km of the segment
while maximum sustained wind is at least 64 kt. Population is
deliberately NOT a feature: people do not cause the impact, they
are the exposure the allocation protects.
"""
import math

FEATURES = [
    "wind_kt", "pres_mb", "wind_trend_24", "speed_kmh", "abs_lat",
    "month", "dist2land_km", "age_h", "seg_dist_km", "alignment",
    "along_km", "cross_abs_km", "eta_h", "min_dist_persist_km",
    "closing_kmh", "wind_x_proximity", "lat_diff", "ri_24",
]

EARTH_R_KM = 6371.0


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians((lon2 - lon1 + 540.0) % 360.0 - 180.0)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians((lon2 - lon1 + 540.0) % 360.0 - 180.0)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def destination(lat, lon, heading_deg, dist_km):
    d = dist_km / EARTH_R_KM
    h = math.radians(heading_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d)
                   + math.cos(p1) * math.sin(d) * math.cos(h))
    l2 = l1 + math.atan2(math.sin(h) * math.sin(d) * math.cos(p1),
                         math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540.0) % 360.0 - 180.0


def recurvature_deg_per_day(basin, lat, table):
    """Adapted CLIPER heading drift (see docs/algorithms.md).

    ``table`` maps "BASIN|N20" -> mean heading change per day
    measured on IBTrACS best tracks in scripts/train.py. Plain
    persistence is the special case table == {}.
    """
    if not table:
        return 0.0
    band = int(abs(lat) // 10) * 10
    hemi = "N" if lat >= 0 else "S"
    for key in (f"{basin}|{hemi}{band}", f"ALL|{hemi}{band}"):
        if key in table:
            return float(table[key])
    return 0.0


def derive(storm, segment, month, recurvature_table=None):
    """Return (features dict, extras dict) for one segment."""
    lat, lon = float(storm["lat"]), float(storm["lon"])
    slat, slon = float(segment["lat"]), float(segment["lon"])
    wind = float(storm["wind_kt"])
    pres = float(storm.get("pres_mb") or (1010.0 - 0.9 * wind))
    wind24 = storm.get("wind_24h_ago_kt")
    wind_trend = wind - float(wind24) if wind24 is not None else 0.0
    # assess() refuses missing motion before derive() is reached;
    # explicit 0 (stationary / due north) is honoured as given.
    speed_kmh = float(storm.get("speed_kt") or 0.0) * 1.852
    heading = float(storm.get("heading_deg") or 0.0)
    dist = haversine_km(lat, lon, slat, slon)
    brg = bearing_deg(lat, lon, slat, slon)
    align = math.cos(math.radians(brg - heading))
    along = dist * align
    cross = dist * math.sin(math.radians(brg - heading))
    closing = speed_kmh * align
    eta = along / speed_kmh if (speed_kmh > 1.0 and along > 0) else 999.0
    min_dist = abs(cross) if along > 0 else dist
    feats = {
        "wind_kt": wind,
        "pres_mb": pres,
        "wind_trend_24": wind_trend,
        "speed_kmh": speed_kmh,
        "abs_lat": abs(lat),
        "month": float(month),
        # A true 0 (over land / at landfall) is a fact, not a
        # missing value; only None falls back to segment distance.
        "dist2land_km": float(storm["dist2land_km"])
        if storm.get("dist2land_km") is not None else dist,
        "age_h": float(storm.get("age_h") or 0.0),
        "seg_dist_km": dist,
        "alignment": align,
        "along_km": along,
        "cross_abs_km": abs(cross),
        "eta_h": min(eta, 999.0),
        "min_dist_persist_km": min_dist,
        "closing_kmh": closing,
        "wind_x_proximity": wind * math.exp(-dist / 500.0),
        "lat_diff": slat - lat,
        "ri_24": 1.0 if wind_trend >= 30.0 else 0.0,
    }
    # Adapted CLIPER: drift the heading by the measured basin/latitude
    # recurvature climatology and recompute the segment ETA. Used for
    # feasibility in allocation, not as a model feature.
    drift = recurvature_deg_per_day(storm.get("basin", "ALL"), lat,
                                    recurvature_table or {})
    eta_adj = eta
    if recurvature_table and speed_kmh > 1.0 and dist > 0:
        clat, clon, ch = lat, lon, heading
        best_t, best_d = None, dist
        for step in range(1, 13):
            ch = (ch + drift * 0.25) % 360.0
            clat, clon = destination(clat, clon, ch, speed_kmh * 6.0)
            d = haversine_km(clat, clon, slat, slon)
            if d < best_d:
                best_d, best_t = d, step * 6.0
        if best_t is not None and best_d <= 300.0:
            eta_adj = best_t
    extras = {"dist_km": dist, "bearing_deg": brg, "eta_h": min(eta, 999.0),
              "eta_adj_h": min(eta_adj, 999.0), "drift_deg_day": drift}
    return feats, extras
