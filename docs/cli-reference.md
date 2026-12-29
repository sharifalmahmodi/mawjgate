# CLI reference
    mawjgate assess input.json [--json] [--no-safety]
    mawjgate gate --baseline base.json --candidate cand.json [--format json]
Gate mode (0.6.0, identity hardened 0.7.0): baseline and candidate
must describe the same scenario — the whole payload must match
except teams/shelter_kits/action_hours (and advisory_time, judged
for staleness); any other difference (e.g. a segment's
vulnerability) refuses by path, exit 3. Exit 1 names violations when
the candidate leaves more expected exposure uncovered than the
baseline beyond thresholds; exit 0 passes.
Input fields: `as_of`, `advisory_time`, `teams`, `shelter_kits`,
`action_hours`, `storm` {name, lat, lon, wind_kt, pres_mb?,
heading_deg, speed_kt, wind_24h_ago_kt?, dist2land_km?, age_h?,
basin?}, `segments[]` {name, district?, lat, lon, population,
boats?, shelter_capacity?, vulnerability? (0-1), travel_hours?}.
Output: per-segment distance, adjusted ETA, probability, safety
upper bound, gate (OPEN_SHELTERS / RECALL_BOATS / PREPARE / WATCH /
STALE_ADVISORY), MARSA schedule, uncovered expected exposure,
Arabic control sheet. `--json` emits the full audit object.
`--no-safety` gates on raw probability (for comparison only).
Exit behaviour: missing storm fix (including heading_deg/speed_kt
motion since 0.2.0; explicit 0 is accepted) or empty segments
raise a clear error; a stale advisory is a normal refused
assessment, not a crash.
