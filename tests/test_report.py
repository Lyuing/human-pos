import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from scoring import QUALITY_VERSION
from report import build_report, detail_metrics, restore_bend_score
from guide import indicator_guide


@patch.dict(os.environ, EXPERIMENTAL_SCORING="1")
class ReportTest(unittest.TestCase):
    def test_missing_and_failed(self):
        report = build_report({}, {"sit_stand": {"status": "error", "message": "失败"}})
        self.assertEqual([m["slot"] for m in report["missing"]], ["arm_down", "sit_stand", "walk_side", "flex_side", "bend_front"])
        self.assertEqual(report["sections"][1]["items"][0]["state"], "failed")
        self.assertEqual(report["sections"][2]["items"][0]["state"], "need_video")
        self.assertTrue(all(i["hint"] for g in report["sections"] for i in g["items"]))
        self.assertFalse(any("骨盆" in label for m in report["missing"] for label in m["items"]))

    def test_no_score_or_unsupported_values(self):
        results = {"sit_stand": dict(values=dict(rise_time=1, pelvis_delay=0.1)),
                   "walk_side": dict(values=dict(trunk_mean_angle=90, head_angle=75, pelvis_amp=20, knee_rom_near=50)),
                   "arm_down": dict(values=dict(arm_elev_max=168))}
        report = build_report(results, {})
        self.assertEqual(len(report["missing"]), 2)
        self.assertIsNone(report["score"]["value"])
        self.assertTrue(all(d["value"] is None for d in report["dims"]))
        rows = {i["label"]: i for g in report["sections"] for i in g["items"]}
        for name in ("骨盆幅度", "骨盆延迟", "胸椎曲度 · 起始"):
            self.assertNotIn(name, rows)
        self.assertEqual(rows["坐下时间"]["state"], "unmeasured")
        self.assertEqual(rows["前倾与髋部上升时差"]["value"], 0.1)
        self.assertEqual(detail_metrics([dict(label="骨盆垂直起伏", value=20)]), [])

    def test_optional_front(self):
        result = build_report({"walk_front": dict(values={"knee_angle_L": 180})}, {})
        self.assertEqual(result["sections"][-1]["items"][0]["value"], 180)
        pending = build_report({}, {"walk_front": dict(status="running")})
        self.assertTrue(pending["missing"][-1]["optional"])
        self.assertEqual(pending["sections"][-1]["items"][0]["state"], "pending")

    def test_guide_matches_report(self):
        rows = indicator_guide()
        report = build_report({}, {"walk_front": {"status": "uploaded"}})
        expected = [(s["key"], i["label"], i["hint"]) for s in report["sections"] for i in s["items"]]
        self.assertEqual(expected, [(r["slot"], r["label"], r["text"]) for r in rows
                                   if r["kind"] in ("formula", "unsupported")])
        self.assertEqual(sum(r["kind"] == "score" for r in rows), len(report["dims"]) + 2)
        self.assertTrue(all(r["text"] for r in rows))
        self.assertEqual(len(rows), len({(r["group"], r["label"]) for r in rows}))

    def test_short_report_and_incomplete_replacement(self):
        results = {
            "sit_stand": dict(values=dict(rise_time=1, fall_time=1.2, pelvis_delay=.2, trunk_flex=122)),
            "arm_down": dict(values=dict(arm_elev_max=165, trunk_lean_start=2, trunk_lean_end=5)),
            "walk_side": dict(values=dict(trunk_mean_angle=96, trunk_range=4, cadence=108)),
            "flex_side": dict(values=dict(forward=4, flex=58, return_error=1)),
            "bend_front": dict(values=dict(level=2, lateral=1, left=18, right=21, difference=3)),
        }
        for result in results.values():
            result["quality_version"] = QUALITY_VERSION
            result["values"]["score_ok"] = True
        results["arm_down"]["values"]["complete"] = True
        for slot, result in results.items():
            with patch.dict(result["values"], score_ok=False):
                blocked = build_report(results, {})
                self.assertIsNone(blocked["score"]["value"])
                self.assertEqual(list(blocked["score"]["issues"]), [slot])
                issue = blocked["score"]["issues"][slot]
                self.assertEqual(issue["status"], "需补拍")
                self.assertEqual(issue["dimensions"], [d["label"] for d in blocked["dims"] if d["value"] is None])
                if slot == "bend_front":
                    self.assertTrue(all(d["value"] is None for d in blocked["dims"][:3]))
            for field in ("quality_version", "score_ok", "complete"):
                obj = result if field == "quality_version" else result["values"]
                if field in obj:
                    old = obj.pop(field)
                    self.assertIsNone(build_report(results, {})["score"]["value"], (slot, field))
                    obj[field] = old
        with patch.dict(os.environ, EXPERIMENTAL_SCORING="0"):
            default = build_report(results, {})
            self.assertFalse(default["score"]["enabled"])
            self.assertIsNone(default["score"]["value"])
            self.assertEqual(default["dims"], [])
            self.assertTrue(default["observations"])
            self.assertFalse(any(r["kind"] == "score" for r in indicator_guide()))
        report = build_report(results, {})
        self.assertEqual(sum(len(g["items"]) for g in report["sections"]), 18)
        self.assertEqual(len(report["dims"]), 6)
        self.assertEqual(report["sections"][1]["items"][2]["value"], 32)
        self.assertEqual(report["sections"][2]["items"][0]["value"], 6)
        self.assertEqual(report["dims"][2]["value"], 86)
        self.assertTrue(all(i["note"] for g in report["sections"] for i in g["items"]))
        self.assertTrue(report["score"]["grade"])
        self.assertIn("日常建议", dict(report["score"]["feedback"]))
        self.assertEqual(report["score"]["value"], round(sum(
            d["value"] * d["weight"] for d in report["dims"]) / 100))
        results["arm_down"]["values"]["complete"] = False
        self.assertIsNone(build_report(results, {})["score"]["value"])
        del results["bend_front"]
        self.assertIsNone(build_report(results, {})["dims"][2]["value"])

    def test_saved_bend(self):
        old = dict(quality_version="short-2", values=dict(left=7.2, right=9.1, difference=None,
                   score_ok=False), metrics=[dict(label="左右相差", value=None)])
        updated = restore_bend_score(old)
        self.assertTrue(updated["values"]["score_ok"])
        self.assertEqual(updated["metrics"][0]["value"], 1.9)
        self.assertFalse(old["values"]["score_ok"])
        old["values"]["left"] = None
        self.assertIs(restore_bend_score(old), old)

    def test_default_partial_feedback(self):
        os.environ.pop("EXPERIMENTAL_SCORING", None)
        result = dict(quality_version=QUALITY_VERSION,
                      values=dict(score_ok=True, left=15, right=23, difference=8))
        report = build_report({"bend_front": result}, {})
        score = report["score"]
        self.assertTrue(score["enabled"])
        self.assertIsNone(score["grade"])
        self.assertEqual(report["dims"][2]["grade"], "需关注")
        self.assertIn("左右对称性", dict(score["feedback"])["值得关注"])
        self.assertIn("右侧弯得更多", report["observations"][0])
        result["values"]["score_ok"] = False
        blocked = build_report({"bend_front": result}, {})
        self.assertNotIn("值得关注", dict(blocked["score"]["feedback"]))
        self.assertIn("补拍", str(blocked["score"]["feedback"]))

    def test_grade_boundaries(self):
        from scoring import grade
        self.assertEqual([grade(x) for x in (None, 0, 74, 75, 89, 90, 100)],
                         [None, "需关注", "需关注", "良好", "良好", "优秀", "优秀"])
