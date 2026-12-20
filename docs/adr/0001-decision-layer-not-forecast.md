# ADR 0001 — Decision layer, not a forecast
Status: accepted (2026-12-20)
Track and intensity forecasting is owned by RSMC New Delhi, JTWC,
NHC and AI systems such as Google DeepMind WeatherNext Cyclones.
MawjGate never forecasts the storm and never contradicts the
official advisory. It consumes the current fix and answers the
question advisories do not: which of *our* coastal segments act,
in what order, with the teams and kits we actually have?
Consequence: inputs are a fix + segment list; outputs are a gate
per segment and an allocation. If the advisory and MawjGate
disagree, the advisory wins — printed on every sheet.
