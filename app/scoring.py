"""可解释的工程试算，仅描述与预设动作模板的接近程度，不是临床常模。"""
import os
from math import isfinite

QUALITY_VERSION = "short-2"


def scoring_enabled():
    return os.getenv("EXPERIMENTAL_SCORING", "1") == "1"


def eligible(slot, result):
    values = result.get("values", {})
    return (result.get("quality_version") == QUALITY_VERSION
            and values.get("score_ok") is True
            and (slot != "arm_down" or values.get("complete") is True))


BANDS = "按与示例动作的接近程度分级，90–100 分为优秀，75–89 分为良好，低于 75 分为需关注。分界仅用于解读本次动作。"

ADVICE = {
    "体态平衡性": "调平手机，自然站稳后再拍，看看肩线和身体倾斜是否仍有差异。",
    "躯干活动度": "日常活动时在舒服的范围内缓慢弯腰和侧弯，不要为了分数加大幅度。",
    "左右对称性": "双脚位置保持不变，左右分别缓慢侧弯，回正站稳后再换边。",
    "躯干稳定性": "放下手臂或弯腰回正后，先站稳，再做下一个动作。",
    "运动协调性": "用同一把稳固的椅子，按舒服的节奏起身、站稳、坐下，无需刻意追求等时。",
    "动态姿态控制": "在平坦路面自然行走，固定侧面机位复测，避免刻意挺直身体。",
}


def grade(value):
    if value is None:
        return None
    return "优秀" if value >= 90 else "良好" if value >= 75 else "需关注"


def feedback(dims):
    ranked = sorted((d for d in dims if d["value"] is not None),
                    key=lambda d: d["value"], reverse=True)
    if not ranked:
        return []
    rows = []
    strengths = [d["label"] for d in ranked if d["value"] >= 75]
    focus = [d["label"] for d in reversed(ranked) if d["value"] < 75]
    if strengths:
        rows.append(("表现较好", "、".join(strengths[:2]) + "较接近示例动作。"))
    if focus:
        rows.append(("值得关注", "、".join(focus) + "与示例动作差异较大，可在相同条件下复测。"))
    rows.append(("日常建议", ADVICE[focus[0]] if focus else "保持自然、舒适的活动节奏。复测时尽量使用相同机位和动作速度。"))
    return rows


def evaluate(measurements):
    def closeness(x, span):
        return max(0, 100 * (1 - abs(x) / span))

    def reach(x, target):
        return max(0, min(100, 100 * x / target))

    dims = []

    def add(label, weight, keys, hint, fn):
        args = [measurements.get(k) for k in keys.split()]
        valid = all(isinstance(x, (int, float)) and isfinite(x) for x in args)
        value = round(fn(*args)) if valid else None
        dims.append(dict(label=label, weight=weight, hint=hint, value=value, grade=grade(value),
                         missing=[k for k in keys.split() if k not in measurements]))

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
    return dims, dict(value=total, grade=grade(total), bands=BANDS, feedback=feedback(dims),
                      label="动作表现参考分", version="experimental-2",
                      notice="仅反映与示例动作模板的接近程度，未经临床验证，不代表脊柱健康或疾病风险。")
