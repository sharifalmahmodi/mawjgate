# Contributing

Issues and pull requests are welcome, especially: advisory-feed
adapters (RSMC/JTWC/NHC formats), regional segment/exposure packs,
storm-surge or rainfall-flood layers, and translations of the
control sheet.

Rules that keep the project honest:
- Any model, threshold or algorithm-constant change must re-run
  `scripts/train.py` and update `docs/evaluation.json` and the README
  numbers in the same PR.
- No claim may exceed what the grouped/temporal/leave-basin-out
  evaluation shows. Never claim a segment is safe; WATCH is not safe.
- Tests must pass offline: `python -m unittest discover -s tests`.
