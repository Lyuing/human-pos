import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from report import build_report, detail_metrics
from guide import indicator_guide


class ReportTest(unittest.TestCase):
    def test_missing_and_failed(self):
        report = build_report({}, {"sit_stand": {"status": "error", "message": "失败"}})
        self.assertEqual([m["slot"] for m in report["missing"]], ["arm_down", "sit_stand", "walk_side"])
        self.assertEqual(report["sections"][1]["items"][0]["state"], "failed")
        self.assertEqual(report["sections"][2]["items"][0]["state"], "need_video")
        self.assertTrue(all(i["hint"] for g in report["sections"] for i in g["items"]))
        self.assertFalse(any("骨盆" in label for m in report["missing"] for label in m["items"]))

    def test_no_score_or_unsupported_values(self):
        results = {"sit_stand": dict(values=dict(rise_time=1, pelvis_delay=0.1)),
                   "walk_side": dict(values=dict(trunk_mean_angle=90, head_angle=75, pelvis_amp=20, knee_rom_near=50)),
                   "arm_down": dict(values=dict(arm_elev_max=168))}
        report = build_report(results, {})
        self.assertFalse(report["missing"])
        self.assertIsNone(report["score"]["value"])
        self.assertTrue(all(d["value"] is None for d in report["dims"]))
        rows = {i["label"]: i for g in report["sections"] for i in g["items"]}
        for name in ("骨盆幅度", "骨盆延迟", "胸椎曲度 · 起始"):
            self.assertIsNone(rows[name]["value"])
            self.assertTrue(rows[name]["note"])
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
