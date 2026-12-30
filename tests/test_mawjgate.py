import copy
import json
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mawjgate.allocate import gate_for, marsa_allocate  # noqa: E402
from mawjgate.cli import assess  # noqa: E402
from mawjgate.contracts import InputContractError  # noqa: E402
from mawjgate.features import derive, haversine_km  # noqa: E402
from mawjgate.model import (ModelContractError, load_model,  # noqa: E402
                            model_fingerprint, predict_proba,
                            safety_upper, validate_model)
from mawjgate.report import render  # noqa: E402

STORM = {"name": "TEST", "lat": 14.0, "lon": 58.0, "wind_kt": 110,
         "pres_mb": 950, "heading_deg": 270, "speed_kt": 10,
         "wind_24h_ago_kt": 85, "dist2land_km": 600, "age_h": 96,
         "basin": "NI"}


def seg(name, lat, lon, pop=100000, district="D1", **kw):
    base = {"name": name, "district": district, "lat": lat, "lon": lon,
            "population": pop, "boats": 100, "shelter_capacity": 10000,
            "vulnerability": 0.8, "travel_hours": 4}
    base.update(kw)
    return base


class TestFeatures(unittest.TestCase):
    def test_haversine_known(self):
        # Sanaa -> Aden roughly 300 km
        d = haversine_km(15.35, 44.21, 12.80, 45.03)
        self.assertTrue(280 < d < 330)

    def test_alignment_ahead_vs_behind(self):
        ahead, _ = derive(STORM, seg("A", 14.0, 54.0), 10)
        behind, _ = derive(STORM, seg("B", 14.0, 62.0), 10)
        self.assertGreater(ahead["alignment"], 0.9)
        self.assertLess(behind["alignment"], -0.9)
        self.assertLess(ahead["eta_h"], 900)
        self.assertEqual(behind["eta_h"], 999.0)

    def test_population_not_a_feature(self):
        f1, _ = derive(STORM, seg("A", 14.0, 54.0, pop=1000), 10)
        f2, _ = derive(STORM, seg("A", 14.0, 54.0, pop=10_000_000), 10)
        self.assertEqual(f1, f2)


class TestModel(unittest.TestCase):
    def test_probability_range_and_distance_monotonic(self):
        near, _ = derive(STORM, seg("N", 14.0, 55.0), 10)
        far, _ = derive(STORM, seg("F", 14.0, 48.0), 10)
        behind, _ = derive(STORM, seg("B", 14.0, 64.0), 10)
        p_near, p_far, p_behind = (predict_proba(f)
                                   for f in (near, far, behind))
        for p in (p_near, p_far, p_behind):
            self.assertTrue(0.0 < p < 1.0)
        self.assertGreater(p_near, p_behind)

    def test_safety_upper_inflates_but_bounded(self):
        model = load_model()
        self.assertGreaterEqual(model["safety_kappa"], 1.0)
        for p in (0.001, 0.04, 0.3, 0.9):
            u = safety_upper(p, model)
            self.assertGreaterEqual(u, p)
            self.assertLess(u, 1.0)


class TestGate(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(gate_for(0.35), "OPEN_SHELTERS")
        self.assertEqual(gate_for(0.15), "RECALL_BOATS")
        self.assertEqual(gate_for(0.05), "PREPARE")
        self.assertEqual(gate_for(0.01), "WATCH")

    def test_stale_overrides_everything(self):
        self.assertEqual(gate_for(0.99, stale=True), "STALE_ADVISORY")


class TestMarsa(unittest.TestCase):
    def _segs(self):
        rows = []
        for i, (name, lat, lon, pop, dist) in enumerate([
                ("A", 14.0, 54.0, 300000, "D1"),
                ("B", 14.1, 54.1, 290000, "D1"),
                ("C", 16.0, 52.0, 50000, "D2"),
                ("D", 12.0, 50.0, 40000, "D3")]):
            rows.append({**seg(name, lat, lon, pop, dist),
                         "p_gate": 0.5 - 0.05 * i, "eta_adj_h": 48.0})
        return rows

    def test_equity_floor_covers_districts(self):
        schedule, alloc, summary = marsa_allocate(
            self._segs(), teams=3, shelter_kits=100000)
        districts = {a["district"] for a in schedule}
        self.assertEqual(len(schedule), 3)
        self.assertGreaterEqual(len(districts), 2)
        self.assertEqual(summary["teams_used"], 3)

    def test_stale_allocates_nothing(self):
        schedule, alloc, summary = marsa_allocate(
            self._segs(), teams=3, shelter_kits=100000, stale=True)
        self.assertEqual(schedule, [])
        self.assertTrue(all(s["gate"] == "STALE_ADVISORY" for s in alloc))

    def test_feasibility_discounts_late_action(self):
        rows = self._segs()
        rows[0]["eta_adj_h"] = 2.0     # cannot finish in time
        rows[1]["eta_adj_h"] = 72.0
        _, alloc, _ = marsa_allocate(rows, teams=1, shelter_kits=100000,
                                     use_equity=False)
        by_name = {s["name"]: s for s in alloc}
        self.assertLess(by_name["A"]["feasibility"],
                        by_name["B"]["feasibility"])

    def test_kits_never_exceed_budget(self):
        _, alloc, summary = marsa_allocate(
            self._segs(), teams=4, shelter_kits=300)
        self.assertLessEqual(summary["kits_used"], 300)

    def _need_segs(self, needs):
        # shelter_capacity = need with population large enough that
        # kits_needed == need exactly (verified in the assertions).
        rows = []
        for i, need in enumerate(needs):
            rows.append({**seg("S%d" % i, 12.0 + 0.7 * i,
                               45.0 + 1.3 * i, pop=need * 10,
                               district="D%d" % i,
                               shelter_capacity=need),
                         "p_gate": 0.9 - 0.01 * i, "eta_adj_h": 48.0})
        return rows

    def test_kits_remainder_not_stranded(self):
        # 0.3.0: pre-fix flooring gave 100+100+100 of 400 kits and
        # stranded 100 (25%); largest-remainder distributes all 400.
        schedule, _, summary = marsa_allocate(
            self._need_segs([1000, 1000, 1000]), teams=3,
            shelter_kits=400)
        self.assertEqual([s["kits_needed"] for s in schedule],
                         [1000, 1000, 1000])
        self.assertEqual(sorted(s["kits"] for s in schedule),
                         [100, 150, 150])
        self.assertEqual(summary["kits_used"], 400)

    def test_kits_all_zero_share_now_distributes(self):
        # 0.3.0: exact shares of 16.67 floored to 0 for every segment
        # pre-fix, stranding all 100 kits; now two 50-kit pallets go
        # out and nothing is stranded.
        schedule, _, summary = marsa_allocate(
            self._need_segs([8000] * 6), teams=6, shelter_kits=100)
        self.assertEqual(sorted(s["kits"] for s in schedule),
                         [0, 0, 0, 0, 50, 50])
        self.assertEqual(summary["kits_used"], 100)

    def test_kits_cap_supply_and_fairness_invariants(self):
        needs = [500, 1500, 40000]
        for supply in (1, 49, 51, 130, 999, 4000):
            schedule, _, summary = marsa_allocate(
                self._need_segs(needs), teams=3, shelter_kits=supply)
            by_name = {s["name"]: s for s in schedule}
            kits = [by_name["S%d" % i]["kits"] for i in range(3)]
            self.assertEqual(sum(kits), min(supply, sum(needs)),
                             msg="supply=%d" % supply)
            self.assertEqual(summary["kits_used"], sum(kits))
            for k, need in zip(kits, needs):
                self.assertTrue(0 <= k <= need)
                exact = supply * need / sum(needs)
                self.assertLessEqual(abs(k - exact), 50)

    def test_kits_supply_covers_need_unchanged(self):
        for supply in (2000, 100000):
            schedule, _, summary = marsa_allocate(
                self._need_segs([500, 1500]), teams=2,
                shelter_kits=supply)
            by_name = {s["name"]: s for s in schedule}
            self.assertEqual(by_name["S0"]["kits"], 500)
            self.assertEqual(by_name["S1"]["kits"], 1500)
            self.assertEqual(summary["kits_used"], 2000)

    def test_negative_teams_or_kits_refused(self):
        with self.assertRaises(ValueError):
            marsa_allocate(self._segs(), teams=-1, shelter_kits=100)
        with self.assertRaises(ValueError):
            marsa_allocate(self._segs(), teams=1, shelter_kits=-5)


class TestAssess(unittest.TestCase):
    PAYLOAD = {
        "as_of": "2015-10-31T12:00:00Z",
        "advisory_time": "2015-10-31T09:00:00Z",
        "teams": 3, "shelter_kits": 6000, "action_hours": 12,
        "storm": STORM,
        "segments": [seg("Al Mukalla", 14.54, 49.13, 300000, "Hadramaut"),
                     seg("Hadibu Socotra", 12.65, 54.02, 60000, "Socotra"),
                     seg("Salalah", 17.02, 54.09, 330000, "Dhofar"),
                     seg("Aden", 12.80, 45.03, 1000000, "Aden")],
    }

    def test_end_to_end_and_arabic_sheet(self):
        result = assess(copy.deepcopy(self.PAYLOAD))
        self.assertEqual(len(result["segments"]), 4)
        text = render(result)
        self.assertIn("ورقة التحكم", text)
        self.assertIn("لا يعني الأمان", text)
        json.dumps(result)  # serialisable

    def test_stale_advisory_refused(self):
        payload = copy.deepcopy(self.PAYLOAD)
        payload["advisory_time"] = "2015-10-30T00:00:00Z"
        result = assess(payload)
        self.assertTrue(result["summary"]["stale"])
        self.assertEqual(result["schedule"], [])
        self.assertIn("STALE", render(result))

    def test_out_of_domain_capped(self):
        payload = copy.deepcopy(self.PAYLOAD)
        payload["segments"] = [seg("Faraway", 14.0, 40.0, 5000000, "Far")]
        result = assess(payload)
        self.assertTrue(result["segments"][0]["out_of_domain"])
        self.assertIn(result["segments"][0]["gate"], ("PREPARE", "WATCH"))

    def test_missing_fix_refused(self):
        payload = copy.deepcopy(self.PAYLOAD)
        del payload["storm"]["wind_kt"]
        with self.assertRaises(ValueError):
            assess(payload)

    def test_missing_motion_refused(self):
        # 0.2.0: heading/speed were documented required but silently
        # defaulted to north/stationary; omitting heading flipped
        # 35.6% of gates on 2015+ IBTrACS (docs/missing-motion.json).
        for key in ("heading_deg", "speed_kt"):
            payload = copy.deepcopy(self.PAYLOAD)
            del payload["storm"][key]
            with self.assertRaises(ValueError, msg=key):
                assess(payload)

    def test_explicit_zero_motion_accepted(self):
        payload = copy.deepcopy(self.PAYLOAD)
        payload["storm"]["heading_deg"] = 0
        payload["storm"]["speed_kt"] = 0
        result = assess(payload)
        self.assertEqual(len(result["segments"]), 4)

    def test_dist2land_zero_preserved(self):
        storm = dict(STORM, dist2land_km=0)
        feats, _ = derive(storm, seg("A", 14.0, 54.0), 10)
        self.assertEqual(feats["dist2land_km"], 0.0)


class TestArtifactContract(unittest.TestCase):
    # 0.4.0: the artifact is validated whole or refused by field name
    # (docs/artifact-integrity.json: 26 mutations, legacy scored 23/26).
    def test_missing_kappa_refused_by_name(self):
        m = copy.deepcopy(load_model())
        m.pop("safety_kappa")
        with self.assertRaises(ModelContractError) as ctx:
            validate_model(m)
        self.assertIn("safety_kappa", str(ctx.exception))
        feats, _ = derive(STORM, seg("A", 14.0, 54.0), 10)
        with self.assertRaises(ModelContractError):
            predict_proba(feats, m)  # caller-passed dicts are checked too

    def test_schema_refusals_by_field_name(self):
        cases = [
            ("features", lambda m: m.update(
                features=list(reversed(m["features"])))),
            ("recurvature_deg_day", lambda m: m["recurvature_deg_day"].update(
                {"NI-N10": m["recurvature_deg_day"].pop("NI|N10")})),
            ("horizon_h", lambda m: m.update(horizon_h=0)),
            ("impact_km", lambda m: m.update(impact_km=-150.0)),
            ("label", lambda m: m.pop("label")),
            ("trained_on", lambda m: m.update(trained_on="")),
            ("unknown", lambda m: m.update(surprise=1)),
        ]
        for field, mutate in cases:
            m = copy.deepcopy(load_model())
            mutate(m)
            with self.assertRaises(ModelContractError, msg=field) as ctx:
                validate_model(m, check_checksum=False)
            self.assertIn(field, str(ctx.exception), msg=field)

    def test_swapped_stumps_caught_by_checksum(self):
        m = copy.deepcopy(load_model())
        for st in m["stumps"]:
            st["left"], st["right"] = st["right"], st["left"]
        validate_model(m, check_checksum=False)  # schema-valid...
        with self.assertRaises(ModelContractError) as ctx:
            validate_model(m)  # ...but not the shipped model
        self.assertIn("sha256", str(ctx.exception))

    def test_clean_artifact_valid_and_sheet_fingerprinted(self):
        m = load_model()
        self.assertIs(validate_model(m), m)
        result = assess(copy.deepcopy(TestAssess.PAYLOAD))
        self.assertEqual(result["model_fingerprint"], model_fingerprint(m))
        sheet = render(result)
        self.assertIn(model_fingerprint(m), sheet)
        self.assertIn("2015-10-31", sheet)

    def test_cli_exits_3_on_invalid_artifact(self):
        from unittest import mock
        import mawjgate.cli as cli
        with mock.patch.object(
                cli, "assess",
                side_effect=ModelContractError("safety_kappa: missing")):
            with mock.patch("builtins.open", mock.mock_open(read_data="{}")):
                self.assertEqual(cli.main(["assess", "x.json"]), 3)

class TestInputContract(unittest.TestCase):
    # 0.5.0: payload validated whole or refused by field name
    # (docs/input-contract.json: 38 corruptions, legacy scored 30/38,
    # 15 harmful, 7 unnamed crashes).
    def test_corrupt_fields_refused_by_name(self):
        cases = [
            ("storm.lat", lambda p: p["storm"].update(lat=999)),
            ("storm.wind_kt", lambda p: p["storm"].update(wind_kt=-50)),
            ("storm.heading_deg", lambda p: p["storm"].update(heading_deg=360)),
            ("segments[0].population",
             lambda p: p["segments"][0].update(population=-1)),
            ("segments[0].shelter_capacity",
             lambda p: p["segments"][0].update(shelter_capacity=-5)),
            ("teams", lambda p: p.update(teams=2.9)),
            ("teams", lambda p: p.update(teams=True)),
            ("action_hours", lambda p: p.update(action_hours=0)),
            ("advisory_time",
             lambda p: p.update(advisory_time="2015-11-30T09:00:00Z")),
            ("as_of", lambda p: p.update(as_of="2015-10-31T12:00:00")),
            ("duplicate", lambda p: p["segments"].append(
                copy.deepcopy(p["segments"][0]))),
        ]
        for field, mutate in cases:
            payload = copy.deepcopy(TestAssess.PAYLOAD)
            mutate(payload)
            with self.assertRaises(InputContractError, msg=field) as ctx:
                assess(payload)
            self.assertIn(field, str(ctx.exception), msg=field)

    def test_nan_never_gates_watch(self):
        with self.assertRaises(InputContractError):
            gate_for(float("nan"))
        rows = [dict(seg("A", 14.0, 54.0), p_gate=float("nan"),
                     eta_adj_h=48.0)]
        with self.assertRaises(InputContractError) as ctx:
            marsa_allocate(rows, teams=1, shelter_kits=100)
        self.assertIn("p_gate", str(ctx.exception))

    def test_valid_edges_still_accepted(self):
        payload = copy.deepcopy(TestAssess.PAYLOAD)
        payload["storm"].update(heading_deg=0, speed_kt=0, wind_kt=0)
        payload["segments"][0].update(population=0, vulnerability=1)
        payload["advisory_time"] = payload["as_of"]  # age 0, not future
        result = assess(payload)
        self.assertEqual(result["advisory_age_h"], 0.0)
        self.assertEqual(len(result["segments"]), 4)

    def test_cli_exits_2_on_invalid_input(self):
        from unittest import mock
        import mawjgate.cli as cli
        bad = json.dumps({"storm": {"lat": 999}, "segments": []})
        with mock.patch("builtins.open", mock.mock_open(read_data=bad)):
            self.assertEqual(cli.main(["assess", "x.json"]), 2)
        with mock.patch("builtins.open", mock.mock_open(read_data="{no")):
            self.assertEqual(cli.main(["assess", "x.json"]), 2)




class TestCiGate(unittest.TestCase):
    def _payload(self, **over):
        import pathlib
        base = json.loads(pathlib.Path(
            "examples/ci-gate/baseline.json").read_text())
        base.update(over)
        return base

    def test_gate_passes_identical_and_fails_regressed(self):
        from mawjgate.gate import compare_payloads
        base = self._payload()
        ok = compare_payloads(base, self._payload())
        self.assertTrue(ok["passed"])
        bad = compare_payloads(base, self._payload(teams=1,
                                                   shelter_kits=500))
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["candidate"]["uncovered_open_shelters"], 1)
        self.assertTrue(any("OPEN_SHELTERS" in v
                            for v in bad["violations"]))
        self.assertTrue(any("Socotra" in v for v in bad["violations"]))

    def test_gate_refusals_by_name(self):
        from mawjgate.gate import GateRefusal, compare_payloads
        base = self._payload()
        other_storm = self._payload()
        other_storm["storm"] = {**base["storm"], "wind_kt": 60}
        with self.assertRaises(GateRefusal):
            compare_payloads(base, other_storm)
        stale = self._payload(advisory_time="2015-10-30T00:00:00Z")
        with self.assertRaises(GateRefusal):
            compare_payloads(stale, stale)
        report = compare_payloads(base, stale)
        self.assertFalse(report["passed"])
        self.assertTrue(any("STALE_ADVISORY" in v
                            for v in report["violations"]))

    def test_gate_refuses_segment_rewrite_by_path(self):
        # 0.7.0: identity covered only name/district/lat/lon/
        # population, so zeroing vulnerability on non-OPEN segments
        # let a teams 4 -> 2 cut pass at 100% covered / 0 uncovered.
        from mawjgate.gate import GateRefusal, compare_payloads
        base = self._payload()
        for field, value in (("vulnerability", 0), ("travel_hours", 720),
                             ("boats", 0), ("shelter_capacity", 0)):
            cand = self._payload(teams=2, shelter_kits=500)
            cand["segments"][1][field] = value
            with self.assertRaises(GateRefusal) as ctx:
                compare_payloads(base, cand)
            self.assertIn(f"segments[1].{field}", str(ctx.exception))
        cand = self._payload(teams=2, shelter_kits=500)
        for seg in cand["segments"]:
            if seg["name"] not in ("Hadibu (Socotra)", "Al Mukalla"):
                seg["vulnerability"] = 0
        with self.assertRaises(GateRefusal):
            compare_payloads(base, cand)

    def test_gate_refuses_scenario_rewrite(self):
        from mawjgate.gate import GateRefusal, compare_payloads
        base = self._payload()
        shifted = self._payload(teams=2,
                                as_of="2016-06-30T12:00:00Z",
                                advisory_time="2016-06-30T09:00:00Z")
        with self.assertRaises(GateRefusal) as ctx:
            compare_payloads(base, shifted)
        self.assertIn("as_of", str(ctx.exception))
        annotated = self._payload()
        annotated["segments"][0]["note"] = "annotation"
        with self.assertRaises(GateRefusal) as ctx:
            compare_payloads(base, annotated)
        self.assertIn("segments[0].note", str(ctx.exception))
        dropped = self._payload()
        del dropped["segments"][0]["vulnerability"]
        with self.assertRaises(GateRefusal):
            compare_payloads(base, dropped)

    def test_gate_still_judges_response_only_and_stale(self):
        # Controls that must not become refusals: response-config
        # changes are judged; a stale advisory is a violation.
        from mawjgate.gate import compare_payloads
        base = self._payload()
        report = compare_payloads(
            base, self._payload(teams=3, shelter_kits=4000,
                                action_hours=18))
        self.assertIn("passed", report)
        stale = self._payload(advisory_time="2015-10-30T00:00:00Z")
        report = compare_payloads(base, stale)
        self.assertFalse(report["passed"])
        self.assertTrue(any("STALE_ADVISORY" in v
                            for v in report["violations"]))


class TestTextDoor(unittest.TestCase):
    # 0.8.0: the three JSON text doors decode strictly; on 0.7.0 a
    # duplicate "teams" 4-then-1 silently cut allocation 4 -> 1
    # segments on the Chapala example with exit 0
    # (docs/text-door.json).
    def _tmp(self, data):
        import tempfile
        with tempfile.NamedTemporaryFile(
                "wb", suffix=".json", delete=False) as fh:
            fh.write(data if isinstance(data, bytes)
                     else data.encode())
            return fh.name

    def _example(self):
        path = os.path.join(os.path.dirname(__file__), "..", "examples",
                            "chapala-2015-10-31.json")
        return open(path, encoding="utf-8").read()

    def test_duplicate_teams_refused_exit_2(self):
        import mawjgate.cli as cli
        text = self._example().replace(
            '"teams":4', '"teams":4,"teams":1', 1)
        self.assertEqual(cli.main(["assess", self._tmp(text),
                                   "--json"]), 2)
        escaped = self._example().replace(
            '"teams":4', '"teams":4,"\\u0074eams":1', 1)
        self.assertEqual(cli.main(["assess", self._tmp(escaped)]), 2)
        identical = self._example().replace(
            '"teams":4', '"teams":4,"teams":4', 1)
        self.assertEqual(cli.main(["assess", self._tmp(identical)]), 2)

    def test_constants_oversized_deep_utf8_surrogate_exit_2(self):
        import mawjgate.cli as cli
        ex = self._example()
        cases = [
            ex.replace('"action_hours"', '"_probe":NaN,"action_hours"',
                       1),
            ex.replace('"action_hours"',
                       '"_probe":1e999,"action_hours"', 1),
            ex.replace('"action_hours"',
                       '"_probe":' + "9" * 5000 + ',"action_hours"', 1),
            ex.replace('"action_hours"',
                       '"_probe":' + "[" * 101 + "]" * 101 +
                       ',"action_hours"', 1),
            ex.replace('"Hadibu (Socotra)"', '"Hadibu \\ud800"', 1),
            b'{"storm": {"name": "X\xff"}}',
        ]
        for data in cases:
            self.assertEqual(cli.main(["assess", self._tmp(data)]), 2)

    def test_gate_duplicate_teams_refused_exit_3(self):
        import mawjgate.cli as cli
        base = os.path.join(os.path.dirname(__file__), "..", "examples",
                            "ci-gate", "baseline.json")
        cand = open(base, encoding="utf-8").read().replace(
            '"teams": 4', '"teams": 1, "teams": 4', 1)
        self.assertEqual(cli.main(["gate", "--baseline", base,
                                   "--candidate", self._tmp(cand)]), 3)

    def test_model_duplicate_kappa_refused_by_name(self):
        path = os.path.join(os.path.dirname(__file__), "..", "src",
                            "mawjgate", "data", "model.json")
        text = open(path, encoding="utf-8").read().replace(
            '"safety_kappa": 1.75',
            '"safety_kappa": 1.0, "safety_kappa": 1.75')
        with self.assertRaises(ModelContractError) as ctx:
            load_model(self._tmp(text))
        self.assertIn("duplicate key", str(ctx.exception))
        with self.assertRaises(ModelContractError):
            load_model(self._tmp(b'{"x": "\xff"}'))

    def test_valid_text_still_accepted(self):
        import mawjgate.cli as cli
        ex = self._example().replace(
            '"action_hours"',
            '"_probe":{"deep":' + "[" * 50 + "1" + "]" * 50 +
            ',"n":' + "9" * 30 + '},"action_hours"', 1)
        self.assertEqual(cli.main(["assess", self._tmp(ex),
                                   "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
