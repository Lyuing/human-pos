import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from charts import chart_data


def samples():
    t = [i / 30 for i in range(120)]
    s = dict(t=t, w0=15, w1=105, steps=[30, 60], nm="左", fm="右", far_ok=False,
             kneeN=t, trunk=t, ank_sep=t)
    yield chart_data("walk_side", s)
    yield chart_data("walk_front", dict(t=t, angL=t, angR=[float("nan")] + t[1:], valid=[False] + [True]*119))
    yield chart_data("sit_stand", dict(t=t, fps=30, rises=[(15, 30)], falls=[(60, 90)], u=t, lean=t))
    yield chart_data("arm_down", dict(t=t, ia=30, ib=90, lean=t, elev=t, kyph=t))


class ChartTest(unittest.TestCase):
    def test_panels(self):
        side, front, sit, arm = json.loads(json.dumps(list(samples()), allow_nan=False))
        self.assertEqual(side["times"][0], 0.5)
        self.assertEqual(side["panels"][2]["steps"], [15, 45])
        self.assertEqual(len(side["panels"][0]["lines"]), 1)
        self.assertIsNone(front["panels"][0]["lines"][0]["values"][0])
        self.assertEqual(sit["panels"][0]["bands"][1], [2, 3, "坐下"])
        self.assertEqual(sit["panels"][0]["lines"][0]["values"][30], 100)
        self.assertTrue(all(p["bands"] == [[1, 3, "下放"]] for p in arm["panels"]))


if __name__ == "__main__":
    unittest.main()
