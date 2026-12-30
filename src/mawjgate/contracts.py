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

Text door (0.8.0): every contract above validates an already-parsed
dict, but the three JSON text doors (assess input file, gate payload
files, model artifact) used plain json.load — so the text could say
two things and only the last was scored. Measured live on unmodified
0.7.0 (Chapala example control teams 4, kits 8000, 4 segments
allocated, max p_upper 0.5790, uncovered 2,599): duplicate "teams"
4-then-1 (also via an escaped key) cut allocation to 1 segment and
raised uncovered to 37,920 with exit 0, duplicate storm "wind_kt"
110-then-30 downgraded both OPEN_SHELTERS to PREPARE, a nested
duplicate segment "population" changed uncovered to 1,019;
NaN/Infinity/1e999 in _-metadata scored; a 5000-digit integer,
depth-10000 nesting, invalid UTF-8 and a lone surrogate each crashed
with an unnamed traceback; a gate candidate with duplicate "teams"
1-then-4 passed; model.json with duplicate "safety_kappa"
1.0-then-shipped loaded (checksum sees only the parsed dict).
strict_json_loads() now decodes every text door: duplicate keys at
any depth (identical values too — the text is ambiguous),
NaN/Infinity constants, float overflow (1e999), integers over 30
digits, nesting over 100, invalid UTF-8 and lone surrogates are
refused by name before any contract or scoring runs. Declared
residuals: dict-API callers bypass the text door by construction
(the parsed-dict contracts still apply); the digit/depth limits
apply inside _-metadata too. See docs/text-door.json.
"""
import datetime
import json
import math


class InputContractError(ValueError):
    """Raised when an assess payload / allocation input is malformed."""


MAX_JSON_DEPTH = 100
MAX_JSON_INT_DIGITS = 30


def strict_json_loads(data, source="input"):
    """Decode JSON text at a text door, refusing ambiguity by name (0.8.0).

    `data` is bytes (decoded as strict UTF-8) or str. Raises
    InputContractError naming the defect; callers map it to their
    existing exit code (assess 2, gate 3, model artifact 3 via
    ModelContractError). Valid documents parse to exactly what
    json.loads produced before.
    """
    if isinstance(data, (bytes, bytearray)):
        try:
            text = bytes(data).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InputContractError(
                f"{source}: not valid UTF-8 ({exc}); re-save the file "
                "as UTF-8 JSON") from None
    else:
        text = data

    # Depth pre-scan (string-aware): json's own recursion limit would
    # otherwise crash unnamed on deeply nested text.
    depth = 0
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise InputContractError(
                    f"{source}: JSON nesting deeper than "
                    f"{MAX_JSON_DEPTH} levels refused (text door)")
        elif ch in "]}":
            depth -= 1

    def no_duplicates(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise InputContractError(
                    f"{source}: duplicate key {key!r} — the file says "
                    "two things and only the last would be scored; "
                    "keep one value per key")
            obj[key] = value
        return obj

    def no_constant(name):
        raise InputContractError(
            f"{source}: {name} is not valid JSON and is refused at "
            "the text door (write a finite number)")

    def finite_float(token):
        value = float(token)
        if not math.isfinite(value):
            raise InputContractError(
                f"{source}: number {token[:32]} overflows to infinity "
                "and is refused at the text door")
        return value

    def bounded_int(token):
        if len(token.lstrip("-")) > MAX_JSON_INT_DIGITS:
            raise InputContractError(
                f"{source}: integer with more than "
                f"{MAX_JSON_INT_DIGITS} digits refused at the text "
                "door (oversized integer)")
        return int(token)

    try:
        parsed = json.loads(text, object_pairs_hook=no_duplicates,
                            parse_constant=no_constant,
                            parse_float=finite_float,
                            parse_int=bounded_int)
    except InputContractError:
        raise
    except json.JSONDecodeError as exc:
        raise InputContractError(
            f"{source}: not valid JSON ({exc})") from None
    except RecursionError:
        raise InputContractError(
            f"{source}: JSON nesting too deep (text door)") from None

    def check_strings(value):
        if isinstance(value, str):
            if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise InputContractError(
                    f"{source}: lone surrogate in a string refused at "
                    "the text door (it cannot be printed or encoded "
                    "as UTF-8)")
        elif isinstance(value, dict):
            for k, v in value.items():
                check_strings(k)
                check_strings(v)
        elif isinstance(value, list):
            for v in value:
                check_strings(v)

    check_strings(parsed)
    return parsed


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
