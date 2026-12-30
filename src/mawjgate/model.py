"""Auditable JSON model: gradient-boosted stumps trained from scratch
in scripts/train.py (numpy only there), evaluated here with the
standard library only. Platt calibration, the safety odds-inflation
kappa and the adapted-CLIPER recurvature table ship inside the same
JSON so every number in a report can be traced.

0.4.0 artifact contract: the artifact is validated whole on load (and
when a caller passes a model dict in) and refused by field name if
malformed. Before 0.4.0 nothing was validated: a missing safety_kappa
silently defaulted to 1.0 (removing the safety inflation), the
features list was never compared with FEATURES, and the recurvature
table / horizon / impact definition were never checked. Schema
catches structural/physical nonsense; the embedded sha256 catches
schema-valid-but-wrong values. Neither is claimed to do the other's
job (counts in docs/artifact-integrity.json).
"""
import hashlib
import json
import math
import os
import re

from .contracts import InputContractError, strict_json_loads
from .features import FEATURES

_PATH = os.path.join(os.path.dirname(__file__), "data", "model.json")
_cache = None
_validated_ids = set()
_TOP_KEYS = {"init", "lr", "stumps", "platt", "safety_kappa",
             "recurvature_deg_day", "features", "horizon_h",
             "impact_km", "impact_kt", "label", "trained_on", "sha256"}
# "BASIN|band" as produced by scripts/train.py, e.g. "NI|N10", "ALL|S20".
_RECURVATURE_KEY = re.compile(r"^[A-Z]{2,3}\|([NS])(\d{1,2})$")


class ModelContractError(ValueError):
    """Raised when a model artifact fails schema/checksum validation (0.4.0)."""


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def artifact_sha256(model):
    body = {k: v for k, v in model.items() if k != "sha256"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def model_fingerprint(model):
    return artifact_sha256(model)[:16]


def validate_model(model, check_checksum=True):
    problems = []
    if not isinstance(model, dict):
        raise ModelContractError(f"model: expected object, got {type(model).__name__}")
    unknown = sorted(set(model) - _TOP_KEYS)
    if unknown:
        problems.append(f"unknown top-level keys {unknown}")
    missing = sorted(_TOP_KEYS - set(model))
    if missing:
        problems.append(f"missing top-level keys {missing}")
    if model.get("features") != FEATURES:
        problems.append("features: does not match mawjgate.features.FEATURES exactly")
    if not _finite(model.get("init")):
        problems.append("init: not a finite number")
    if not _finite(model.get("lr")) or model.get("lr", 0) <= 0:
        problems.append("lr: need finite lr > 0")
    stumps = model.get("stumps")
    if not isinstance(stumps, list) or not stumps:
        problems.append("stumps: must be a non-empty list")
    else:
        for i, st in enumerate(stumps):
            if (not isinstance(st, dict) or set(st) != {"f", "thr", "left", "right"}
                    or not isinstance(st.get("f"), int) or isinstance(st.get("f"), bool)
                    or not 0 <= st.get("f", -1) < len(FEATURES)
                    or not all(_finite(st.get(k)) for k in ("thr", "left", "right"))):
                problems.append(f"stumps[{i}]: invalid stump")
                break
    platt = model.get("platt")
    if (not isinstance(platt, dict) or set(platt) != {"a", "b"}
            or not _finite(platt.get("a")) or not _finite(platt.get("b"))
            or platt.get("a", 0) <= 0):
        problems.append("platt: need finite a > 0 and finite b")
    kappa = model.get("safety_kappa")
    if not _finite(kappa) or kappa < 1:
        problems.append("safety_kappa: need finite safety_kappa >= 1 "
                        "(missing kappa must never silently remove the safety inflation)")
    table = model.get("recurvature_deg_day")
    if not isinstance(table, dict) or not table:
        problems.append("recurvature_deg_day: must be a non-empty object "
                        "(a missing table must never silently degrade ETA "
                        "to plain persistence)")
    else:
        for key in sorted(table):
            m = _RECURVATURE_KEY.match(key) if isinstance(key, str) else None
            if (m is None or int(m.group(2)) % 10 != 0
                    or int(m.group(2)) > 90 or not _finite(table[key])):
                problems.append(
                    f"recurvature_deg_day[{key!r}]: need BASIN|band key "
                    "(e.g. NI|N10) with a finite value")
                break
    for key in ("horizon_h", "impact_km", "impact_kt"):
        if not _finite(model.get(key)) or model.get(key, 0) <= 0:
            problems.append(f"{key}: need finite {key} > 0 "
                            "(the impact definition must never silently vanish)")
    for key in ("label", "trained_on"):
        v = model.get(key)
        if not isinstance(v, str) or not v.strip():
            problems.append(f"{key}: must be a non-empty string "
                            "(provenance must never silently vanish)")
    if problems:
        raise ModelContractError("invalid model artifact: " + "; ".join(problems))
    if check_checksum and model.get("sha256") != artifact_sha256(model):
        raise ModelContractError(
            "sha256: artifact checksum mismatch (schema-valid but not the shipped model)")
    return model


def load_model(path=None):
    global _cache
    if path is None and _cache is not None:
        return _cache
    with open(path or _PATH, "rb") as fh:
        try:
            # 0.8.0 text door, before schema/checksum validation.
            model = strict_json_loads(fh.read(),
                                      source="model artifact")
        except InputContractError as exc:
            raise ModelContractError(str(exc)) from None
    validate_model(model)
    _validated_ids.add(id(model))
    if path is None:
        _cache = model
    return model


def _checked(model):
    model = model or load_model()
    if id(model) not in _validated_ids:
        validate_model(model)
        _validated_ids.add(id(model))
    return model


def predict_proba(feats, model=None):
    """P(damaging impact on this segment within 72 h)."""
    model = _checked(model)
    score = model["init"]
    x = [float(feats[name]) for name in FEATURES]
    for stump in model["stumps"]:
        score += model["lr"] * (stump["left"] if x[stump["f"]] <= stump["thr"]
                                else stump["right"])
    a, b = model["platt"]["a"], model["platt"]["b"]
    z = a * score + b
    return 1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z))))


def safety_upper(p, model=None):
    """Odds-space safety inflation used by the segment gate.

    kappa is calibrated in scripts/train.py on held-out storms so
    that segments the gate clears as WATCH realise a damaging
    impact within 72 h at most at the declared tolerance.
    Inflating odds, not probability, can never push p past 1 and
    bites hardest in the mid-range where the decision flips.
    A cleared segment is never "safe" — it is below the cheapest
    action threshold on this advisory.
    """
    model = _checked(model)
    kappa = float(model["safety_kappa"])
    p = min(max(p, 1e-6), 1 - 1e-6)
    odds = kappa * p / (1.0 - p)
    return odds / (1.0 + odds)
