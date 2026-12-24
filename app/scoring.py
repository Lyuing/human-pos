"""可解释的工程试算，仅描述与预设动作模板的接近程度，不是临床常模。"""
import os
from math import isfinite

QUALITY_VERSION = "short-2"


def scoring_enabled():
    return os.getenv("EXPERIMENTAL_SCORING") == "1"


def eligible(slot, result):
    values = result.get("values", {})
    return (result.get("quality_version") == QUALITY_VERSION
            and values.get("score_ok") is True
            and (slot != "arm_down" or values.get("complete") is True))


def evaluate(measurements):
    def closeness(x, span):
        return max(0, 100 * (1 - abs(x) / span))

    def reach(x, target):
        return max(0, min(100, 100 * x / target))

    dims = []

    def add(label, weight, keys, hint, fn):
        args = [measurements.get(k) for k in keys.split()]
        valid = all(isinstance(x, (int, float)) and isfinite(x) for x in args)
        dims.append(dict(label=label, weight=weight, hint=hint,
                         value=round(fn(*args)) if valid else None))

    add("体态平衡性", 20, "forward lateral level",
        "站立前倾、侧倾、双肩倾角分别按偏离 0° 的程度计分，尺度为 30°、20°、15°，取平均。",
        lambda a, b, c: (closeness(a, 30) + closeness(b, 20) + closeness(c, 15)) / 3)
    add("躯干活动度", 20, "flex left right",
        "弯腰、左弯、右弯分别按 60°、20°、20° 的示例幅度折算百分比，各项封顶 100，再取平均。请勿为得分加大动作。",
        lambda a, b, c: (reach(a, 60) + reach(b, 20) + reach(c, 20)) / 3)
    add("左右对称性", 15, "left right difference",
        "较小侧弯幅度除以较大侧幅度，换算为百分比。",
        lambda a, b, _: 100 * min(a, b) / max(a, b) if max(a, b) else 0)
    add("躯干稳定性", 15, "return_error trunk_lean_start trunk_lean_end",
        "回正偏差和放臂前后倾角差分别按 15° 的尺度计分，取平均。",
        lambda a, b, c: (closeness(a, 15) + closeness(b - c, 15)) / 2)
    add("运动协调性", 15, "rise_time fall_time pelvis_delay",
        "起坐用时相近程度（较短除以较长）和前倾时差与示例节拍 0.2 秒的接近程度（尺度 1 秒）各占一半。",
        lambda a, b, c: (100 * min(a, b) / max(a, b, 1e-6) + closeness(c - .2, 1)) / 2)
    add("动态姿态控制", 15, "walk_lean trunk_range",
        "步行平均前倾和前倾变化范围分别按 30°、20° 的尺度计分，取平均。",
        lambda a, b: (closeness(a, 30) + closeness(b, 20)) / 2)
    complete = all(d["value"] is not None for d in dims)
    total = round(sum(d["value"] * d["weight"] for d in dims) / 100) if complete else None
    return dims, dict(value=total, label="动作综合分（试算）", version="experimental-2",
                      notice="仅反映与示例动作模板的接近程度，未经临床验证，不代表脊柱健康或疾病风险。")
