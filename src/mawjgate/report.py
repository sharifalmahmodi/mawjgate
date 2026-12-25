"""Human-readable report: English summary + Arabic control sheet."""
from .allocate import GATE_AR


def render(result):
    s = result["summary"]
    storm = result["storm"]
    lines = []
    lines.append("MawjGate — last-mile cyclone decision gate & MARSA allocation")
    lines.append("=" * 64)
    lines.append(f"Model fingerprint: {result.get('model_fingerprint', '?')}   "
                 f"sheet valid for assessment time {result['as_of']} "
                 f"(re-assess on the next advisory; do not reuse stale sheets)")
    lines.append(f"Storm {storm.get('name', '?')}  as of {result['as_of']}  "
                 f"advisory age {result['advisory_age_h']:.1f} h"
                 f"{'  STALE' if s['stale'] else ''}")
    lines.append(f"wind {storm['wind_kt']:.0f} kt  heading "
                 f"{storm.get('heading_deg', 0):.0f} deg  speed "
                 f"{storm.get('speed_kt', 0):.0f} kt  segments: "
                 f"{len(result['segments'])}  teams: {s['teams']}  "
                 f"shelter kits: {s['shelter_kits']}")
    lines.append("")
    lines.append("Segments (gate uses safety-upper P(damaging impact "
                 "within 72 h)):")
    for c in sorted(result["segments"], key=lambda x: -x["p_upper"]):
        eta = (f"{c['eta_adj_h']:.0f}h" if c["eta_adj_h"] < 900 else "  -")
        alloc = (f"ALLOCATED team + {c['kits']} kits"
                 if c["allocated"] else "not allocated")
        lines.append(
            f"  {c['name'][:22]:<22} {c.get('district', '-')[:14]:<14} "
            f"dist {c['dist_km']:6.0f}km  ETA {eta:>4}  "
            f"p={c['p_impact']:.0%} (upper {c['p_upper']:.0%})  "
            f"{c['gate']:<14} {alloc}"
            f"{'  [out of domain, capped]' if c.get('out_of_domain') else ''}")
    lines.append("")
    lines.append("MARSA allocation (equity floor first, then marginal "
                 "expected protected people):")
    if result["schedule"]:
        for i, a in enumerate(result["schedule"], 1):
            lines.append(
                f"  {i}. {a['name']} ({a.get('district', '-')}) {a['gate']} "
                f"team + {a['kits']} kits, feasibility "
                f"{a['feasibility']:.2f} [{a['phase']}]")
    elif s["stale"]:
        lines.append("  (refused: advisory is stale — get a fresh "
                     "official advisory first)")
    else:
        lines.append("  (no segment above PREPARE — watch and re-check "
                     "on the next advisory)")
    lines.append(f"Used {s['teams_used']} of {s['teams']} teams, "
                 f"{s['kits_used']} of {s['shelter_kits']} kits. "
                 f"Uncovered expected exposure: "
                 f"{s['uncovered_expected_people']:.0f} people in "
                 f"{s['uncovered_segments']} segment(s).")
    for r in s["revisit"][:5]:
        lines.append(f"  uncovered {r['name']} ({r['district']}) {r['gate']} "
                     f"— {r['expected_uncovered_people']:.0f} expected "
                     f"people uncovered")
    lines.append("")
    lines.append("Arabic control sheet / ورقة التحكم:")
    for c in sorted(result["segments"], key=lambda x: -x["p_upper"]):
        lines.append(f"  {c['name']} ({c.get('district', '-')}): "
                     f"{GATE_AR[c['gate']]}")
    lines.append("تنبيه: هذه الأداة دعم قرار لا بديل عن النشرة الرسمية "
                 "للأرصاد والدفاع المدني. «راقب» لا يعني الأمان أبدًا.")
    lines.append("Note: decision support only — never a substitute for "
                 "the official meteorological / civil-defence advisory. "
                 "WATCH never means safe.")
    return "\n".join(lines)
