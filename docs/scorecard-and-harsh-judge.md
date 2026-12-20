# Scorecard and harsh judge
100-point scorecard, same rubric as the previous flagship
(JaradGate 92 = impact 20, novelty 14, depth 18, measurement 14,
production/safety 8, presentation/adoption/livelihood 9,
acceptance impression 9). MawjGate must beat the total and win at
least two major dimensions without a large depth/measurement/
safety regression.

| Dimension | JaradGate | MawjGate | Evidence |
|---|---:|---:|---|
| Impact / suffering | 20 | 19 | 1.1M affected Chapala (OCHA), Gonu $4.2B/50 deaths (WMO), Al-Mahra EWS inactive; global cyclone coasts — but episodic, not annual like locusts |
| Novelty / out-of-box | 14 | 14 | Decision layer below WeatherNext/RSMC: segment probability + cost gate + MARSA + stale refusal + Arabic; gap documented, no world-first claim |
| Depth / >1-year system | 18 | **19** | Two action types, stale-advisory refusal, equity/feasibility/redundancy/travel, adapted CLIPER, ADRs, runbook, audit JSON |
| Measurement / comparisons | 14 | **15** | 4,854 storms since 1980, grouped AUC 0.922, temporal 0.930, leave-NI-out 0.890, full-candidate 247,635 rows, MARSA vs 5 baselines + 4 ablations |
| Production / safety | 8 | **9** | Stale-fix refusal, missing-fix refusal, calibrated kappa 1.75 (cleared realised 0.5% <= 0.5%), never-safe wording, offline zero-dep |
| Presentation / adoption / livelihood | 9 | 9 | Real screenshots, payer/pricing hypothesis, Action/CI; no users yet |
| Acceptance impression | 9 | 9 | README leads with measured capture; logistic beating stumps on AUC printed |
| **Total** | **92** | **94** | Wins depth + measurement + production; loses impact by 1, declared |

## Harsh judge
- "WeatherNext already forecasts cyclones." Yes — MawjGate is the
  decision layer below the forecast (ADR 0001), allocating teams
  and kits per segment. Different question, complementary tool.
- "Logistic beats your model on AUC." Printed in benchmarks. The
  shipped stumps win AP where allocation happens and calibrate to
  true prevalence; swapping in logistic is a one-file change if a
  deployment prefers it.
- "Cities are not coastal segments." Correct: GeoNames cities are
  exposure proxies for training/backtest. Deployment segments are
  coordinator-defined; the model features do not include
  population, so the transfer is geometric, not demographic.
- "Impact = 150 km at 64 kt ignores surge and rain." Declared in
  operations doc; pair with flood warnings. A surge model needs
  bathymetry this tool does not pretend to have.
- "Best tracks are cleaner than live fixes." Declared; the
  stale-advisory refusal and safety kappa are the mitigations,
  and local post-storm records are the validation path.
- "Who pays?" Named payers and a testable pricing hypothesis;
  zero revenue claimed. Core MIT for adoption.
