# Architecture
Zero-dependency Python (standard library only at runtime).
- `features.py` — storm x segment geometry/intensity features;
  population is exposure, never a feature. Adapted-CLIPER ETA.
- `model.py` — auditable JSON gradient-boosted stumps + Platt
  calibration + safety kappa + recurvature table, all in
  `data/model.json`; every report number traces to that file.
- `allocate.py` — cost-ratio gate + MARSA allocation (equity
  floor, lead-time feasibility, redundancy decay, travel penalty).
- `report.py` — English summary + Arabic control sheet.
- `gate.py` — CI allocation gate: whole-payload scenario identity
  minus a may-differ allowlist (0.7.0), coverage/district/OPEN
  violations by name.
- `cli.py` — `mawjgate assess input.json [--json] [--no-safety]`;
  stale-advisory (>12 h) and missing-fix refusals.
- `scripts/fetch_data.py` / `scripts/train.py` — reproduce the
  model from IBTrACS + GeoNames with numpy only; training is the
  only place numpy is used, and tests never touch the network.
Data flow: advisory fix + segment list -> per-segment probability
-> safety-inflated gate -> MARSA schedule -> sheet + JSON audit.
