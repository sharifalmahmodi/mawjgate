# Prior art, gap and market
## Suffering, with named sources
- Cyclone Chapala (2015): up to 1.1 million people affected across
  Socotra, Hadramaut and Shabwah; more than 36,000 displaced
  (OCHA/ReliefWeb flash update, 4 Nov 2015).
- Cyclone Mekunu (2018): 328 mm rain in Salalah in 36 h; at least
  17 people missing feared dead on Socotra (WMO).
- Cyclone Gonu (2007): 50 deaths and about US$4.2B damage in Oman
  (WMO) — the country's worst natural disaster on record.
- Al-Mahra governorate (Yemen, ~650,000 people, mostly coastal):
  an early-warning system sought in 2022 remains inactive; losses
  from Chapala, Megh, Sagar, Mekunu and Luban are documented by
  the Sana'a Center policy brief on early warning in Yemen.
- The same last-mile gap — which boats recall, which shelters
  open, where the few warden teams go — recurs on every cyclone
  coast; the model is therefore trained on all basins since 1980
  and validated leave-North-Indian-out for the Arabian Sea.

## What already exists (and what MawjGate is not)
- Official forecasts: RSMC New Delhi (IMD) for the North Indian
  Ocean, JTWC, NHC; national meteorological and civil-defence
  advisories. MawjGate consumes their fix; it never replaces them.
- AI forecasting: Google DeepMind WeatherNext Cyclones
  (open-sourced 2026, used operationally by NHC) predicts track,
  intensity and structure. That is the forecast layer, not the
  segment-level action/allocation layer.
- Humanitarian logistics research allocates relief after landfall
  (shelter/relief optimisation, agent-based post-disaster
  allocation); maritime search-and-rescue allocation (MSAR)
  optimises rescue resources at sea. Neither gives a coastal
  coordinator, before landfall and offline, a per-segment
  damaging-impact probability, a cost-calibrated recall/shelter
  gate, and a team/kit allocation with an Arabic sheet.
- Gap claimed, narrowly: no open tool found in the searched
  sources doing segment-level 72 h damaging-impact probability +
  safety-inflated action gate + lead-time-feasible team/kit
  allocation + stale-advisory refusal, offline, Arabic-first for
  Arabian Sea coasts. This is a documented gap in searched
  sources, not a world-first claim.

## Payer, pricing hypothesis, livelihood
Named payers: district/governorate disaster offices, national
meteorological services' last-mile programmes, fishing
cooperatives and port authorities, humanitarian NGOs running
preparedness in Yemen/Oman/Somalia/Pakistan, and cyclone-shelter
programmes elsewhere. Core is MIT for adoption; the livelihood
model is paid deployment: segment exposure mapping, coordinator
training, advisory-feed integration and seasonal readiness audits
(hypothesis: a per-district seasonal retainer priced against one
avoided false evacuation or one recalled fleet; zero revenue is
claimed today). Objections answered in docs/faq.md: "the advisory
already tells us" (it does not allocate your five teams),
"probabilities confuse coordinators" (the gate speaks actions,
the probability is the audit trail), "our exposure data is weak"
(the tool runs on coordinator estimates and refuses stale fixes).
No buyer has been contacted; outreach texts are prepared for the
author's decision, never sent automatically.
