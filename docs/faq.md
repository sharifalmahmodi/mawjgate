# FAQ
**Does MawjGate forecast cyclones?** No. It is the decision layer
below the official forecast: segment impact probability, action
gate, team/kit allocation. See ADR 0001.
**Why not just follow the advisory cone?** The cone does not know
your segments, boats, shelters, travel times or how many teams
you have. MawjGate allocates exactly those.
**What does WATCH mean?** Below the cheapest action threshold on
this advisory, after safety inflation. It never means safe.
**Why did it refuse?** The advisory was older than 12 hours or
the fix was incomplete. Get a fresh official advisory.
**Is population used to predict impact?** No — deliberately.
Population and boats are exposure protected by allocation.
**Which coasts?** Trained on all basins since 1980, validated
leave-North-Indian-out; the Arabic sheet and example target
Arabian Sea coasts (Yemen, Oman, Somalia, Pakistan).
**Can I reproduce the model?** Yes: scripts/fetch_data.py +
scripts/train.py (numpy only), deterministic seed, evaluation in
docs/evaluation.json.
