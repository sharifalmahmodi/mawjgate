# Operations and safety
## Declared cost table behind the gate
Thresholds are cost ratios, not tuned magic numbers: act when
p_upper x cost(missed damaging impact) > cost(action).
- PREPARE at 0.04: cheap (check shelters, fuel, radios).
- RECALL_BOATS at 0.12: a lost fishing day vs a boat and crew.
- OPEN_SHELTERS at 0.30: disruptive evacuation vs lives in
  fragile housing. A district may re-derive thresholds from its
  own costs; the defaults are printed here so they can be argued.
## Safety rules that cannot be configured away
- Advisory older than 12 h: STALE_ADVISORY, nothing allocated.
- Missing storm fix (lat/lon/wind): refused with an error.
- Missing storm motion (heading_deg/speed_kt): refused with an
  error since 0.2.0 — defaulting to north/stationary flipped 35.6%
  of segment gates on 2015+ IBTrACS replay
  (docs/missing-motion.json). Explicit 0 is accepted.
- WATCH never means safe; printed in English and Arabic on every
  sheet. The official advisory always overrides this tool.
- Safety kappa inflates odds so cleared (WATCH) segments realise
  damaging impact at most at the declared tolerance on held-out
  storms (docs/benchmarks.md).
## Runbook
1. On each official advisory, update the storm fix and
   `advisory_time`; re-run. 2. Act on RECALL_BOATS/OPEN_SHELTERS
   segments in MARSA order; log uncovered segments for mutual aid
   requests. 3. After landfall, record what happened per segment;
   those records are the local validation set. 4. Rollback: the
   tool is a single offline package with a JSON model; keep the
   previous version's sheet if a new advisory contradicts it and
   follow the advisory. No network, accounts or secrets involved.
## Limits
Best-track training data is post-season truth; live fixes are
noisier. Segment exposure is coordinator-supplied. Impact is
defined by centre distance and wind, not storm surge, rain
flooding or wadi flash floods — pair with local flood warnings.
- Domain guard: training candidates were within 900 km. A segment
  farther than 900 km whose adjusted ETA exceeds the 72 h horizon
  is flagged out-of-domain; its gate is capped at PREPARE and its
  allocation value is capped, so extrapolated geometry can never
  order an evacuation or steal a team.
