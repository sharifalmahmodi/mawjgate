"""Input contract (0.5.0): the payload is validated whole, or refused
by field name, before any segment is scored.

Before 0.5.0 assess() checked only that storm lat/lon/wind/heading/
speed were present and segments non-empty. Measured live on the
unmodified 0.4.0 code with one-field corruptions of the real Chapala
example (docs/input-contract.json): storm.lat=999 silently scored
every segment WATCH (OPEN_SHELTERS Al Mukalla p_upper 0.579 -> 0.0033,
no allocation); negative population silently cost Al Mukalla its
team; negative shelter_capacity produced -10,550 kits for one segment
and 12,650 for another; an advisory dated 30 days in the future was
treated as age 0 / fresh; NaN wind scored as if extreme; teams=2.9
was truncated to 2 and teams=True meant 1 team; missing segment
name/lat crashed with a bare KeyError. A coordinator typing one wrong
field got a confident, wrong sheet instead of a refusal.

Ranges are physical, declared here, and deliberately wide (a real
extreme must never be refused): they catch sign/unit/typo corruption,
not meteorology. Unknown extra keys are ignored (declared residual:
a misspelled optional key still falls back to its default).
"""
import datetime
import math


class InputContractError(ValueError):
    """Raised when an assess payload / allocation input is malformed."""


def _num(value, field, lo, hi, problems, required=True):
    if value is None:
        if required:
            problems.append(f"{field}: required")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        problems.append(f"{field}: need a number, got {type(value).__name__}")
        return None
    v = float(value)
    if not math.isfinite(v):
        problems.append(f"{field}: need a finite number, got {value!r}")
        return None
    if v < lo or v > hi:
        problems.append(f"{field}: {v} outside [{lo}, {hi}]")
        return None
    return v


def _count(value, field, problems):
    if isinstance(value, bool) or not isinstance(value, int):
        problems.append(
            f"{field}: need a non-negative integer, got {value!r} "
            "(no silent truncation of 2.9 or True)")
        return None
    if value < 0:
        problems.append(f"{field}: need a non-negative integer, got {value}")
        return None
    return value


def _text(value, field, problems, required=True):
    if value is None:
        if required:
            problems.append(f"{field}: required")
        return None
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{field}: need a non-empty string")
        return None
    return value


def parse_time(value, field, problems):
    """ISO-8601 with an explicit offset. A naive timestamp is refused:
    local-vs-UTC ambiguity is exactly how a stale advisory looks fresh."""
    if not isinstance(value, str):
        problems.append(f"{field}: need an ISO-8601 string with offset")
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        problems.append(f"{field}: not an ISO-8601 timestamp: {value!r}")
        return None
    if dt.tzinfo is None:
        problems.append(
            f"{field}: timestamp needs an explicit offset (e.g. Z); "
            "naive local time is refused, not guessed as UTC")
        return None
    return dt


def validate_payload(payload):
    """Return (as_of, advisory) datetimes or raise InputContractError
    naming every offending field. Nothing is scored on refusal."""
    problems = []
    if not isinstance(payload, dict):
        raise InputContractError(
            f"payload: expected object, got {type(payload).__name__}")
    storm = payload.get("storm")
    if not isinstance(storm, dict):
        problems.append("storm: expected object with the storm fix")
        storm = {}
    _text(storm.get("name"), "storm.name", problems, required=False)
    _num(storm.get("lat"), "storm.lat", -90, 90, problems)
    _num(storm.get("lon"), "storm.lon", -180, 180, problems)
    _num(storm.get("wind_kt"), "storm.wind_kt", 0, 250, problems)
    _num(storm.get("pres_mb"), "storm.pres_mb", 800, 1100, problems,
         required=False)
    heading = _num(storm.get("heading_deg"), "storm.heading_deg",
                   0, 360, problems)
    if heading is not None and heading >= 360:
        problems.append("storm.heading_deg: 360 is north — write 0 "
                        "(range is [0, 360))")
    _num(storm.get("speed_kt"), "storm.speed_kt", 0, 100, problems)
    _num(storm.get("wind_24h_ago_kt"), "storm.wind_24h_ago_kt", 0, 250,
         problems, required=False)
    _num(storm.get("dist2land_km"), "storm.dist2land_km", 0, 20000,
         problems, required=False)
    _num(storm.get("age_h"), "storm.age_h", 0, 24 * 366, problems,
         required=False)
    _text(storm.get("basin"), "storm.basin", problems, required=False)

    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        problems.append("segments: need a non-empty list of segments")
        segments = []
    seen_names = set()
    for i, seg in enumerate(segments):
        f = f"segments[{i}]"
        if not isinstance(seg, dict):
            problems.append(f"{f}: expected object")
            continue
        name = _text(seg.get("name"), f"{f}.name", problems)
        if name is not None:
            if name in seen_names:
                problems.append(
                    f"{f}.name: duplicate segment name {name!r} "
                    "(names are segment identity on the sheet; a "
                    "duplicated segment double-counts its people)")
            seen_names.add(name)
        _text(seg.get("district"), f"{f}.district", problems,
              required=False)
        _num(seg.get("lat"), f"{f}.lat", -90, 90, problems)
        _num(seg.get("lon"), f"{f}.lon", -180, 180, problems)
        _num(seg.get("population"), f"{f}.population", 0, 1e10, problems)
        _num(seg.get("boats"), f"{f}.boats", 0, 1e8, problems,
             required=False)
        _num(seg.get("shelter_capacity"), f"{f}.shelter_capacity", 0,
             1e10, problems, required=False)
        _num(seg.get("vulnerability"), f"{f}.vulnerability", 0, 1,
             problems, required=False)
        _num(seg.get("travel_hours"), f"{f}.travel_hours", 0, 24 * 30,
             problems, required=False)

    if "teams" in payload:
        _count(payload.get("teams"), "teams", problems)
    if "shelter_kits" in payload:
        _count(payload.get("shelter_kits"), "shelter_kits", problems)
    if "action_hours" in payload:
        ah = _num(payload.get("action_hours"), "action_hours", 0, 720,
                  problems)
        if ah is not None and ah <= 0:
            problems.append("action_hours: need action_hours > 0")

    as_of = advisory = None
    if payload.get("as_of") is not None:
        as_of = parse_time(payload["as_of"], "as_of", problems)
    if payload.get("advisory_time") is not None:
        advisory = parse_time(payload["advisory_time"],
                              "advisory_time", problems)
    if as_of is not None and advisory is not None and advisory > as_of:
        problems.append(
            "advisory_time: advisory is dated after as_of "
            f"({payload['advisory_time']} > {payload['as_of']}); a "
            "future advisory must never read as age 0 / fresh")
    if problems:
        raise InputContractError(
            "invalid input: " + "; ".join(problems))
    return as_of, advisory


def validate_allocation(segments, teams, shelter_kits, action_hours):
    """Direct-API guard for marsa_allocate(): NaN p_gate used to gate
    WATCH silently (every NaN comparison is False)."""
    problems = []
    _count(teams, "teams", problems)
    _count(shelter_kits, "shelter_kits", problems)
    ah = _num(action_hours, "action_hours", 0, 720, problems)
    if ah is not None and ah <= 0:
        problems.append("action_hours: need action_hours > 0")
    if not isinstance(segments, (list, tuple)):
        problems.append("segments: need a list of segment dicts")
        segments = []
    for i, seg in enumerate(segments):
        f = f"segments[{i}]"
        if not isinstance(seg, dict):
            problems.append(f"{f}: expected object")
            continue
        _num(seg.get("p_gate"), f"{f}.p_gate", 0, 1, problems)
        _num(seg.get("p_value"), f"{f}.p_value", 0, 1, problems,
             required=False)
        _num(seg.get("lat"), f"{f}.lat", -90, 90, problems)
        _num(seg.get("lon"), f"{f}.lon", -180, 180, problems)
        _num(seg.get("population"), f"{f}.population", 0, 1e10,
             problems, required=False)
        _num(seg.get("boats"), f"{f}.boats", 0, 1e8, problems,
             required=False)
        _num(seg.get("shelter_capacity"), f"{f}.shelter_capacity", 0,
             1e10, problems, required=False)
        _num(seg.get("vulnerability"), f"{f}.vulnerability", 0, 1,
             problems, required=False)
        _num(seg.get("travel_hours"), f"{f}.travel_hours", 0, 24 * 30,
             problems, required=False)
        _num(seg.get("eta_adj_h", seg.get("eta_h")), f"{f}.eta_adj_h",
             0, 1e6, problems, required=False)
    if problems:
        raise InputContractError(
            "invalid allocation input: " + "; ".join(problems))
