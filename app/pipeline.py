"""单个视频位的完整流程：预处理 → 关键点 → 指标 → 曲线图 → 骨骼线视频 → result.json"""
import json
from charts import chart_data
import os

import walk_side, walk_front, sit_stand, arm_down
from common import extract, normalize, render

ACTIONS = {"walk_side": walk_side, "walk_front": walk_front, "sit_stand": sit_stand, "arm_down": arm_down}


def run_slot(slot, video_path, out_dir, progress):
    os.makedirs(out_dir, exist_ok=True)
    mod = ACTIONS[slot]
    norm = os.path.join(out_dir, "_norm.mp4")
    try:
        progress(0.02, "正在预处理视频")
        normalize(video_path, norm)
        progress(0.08, "正在识别人体关键点")
        lms, fps, W, H = extract(norm, lambda p, m: progress(0.08 + 0.5 * p, m))
        progress(0.6, "正在计算指标")
        A = mod.analyse(lms, fps, W, H)
        with open(os.path.join(out_dir, "chart.json"), "w", encoding="utf-8") as f:
            json.dump(chart_data(slot, A["S"]), f, allow_nan=False, ensure_ascii=False)
        render(norm, lms, A["valid"], A["hud"], fps, os.path.join(out_dir, "skeleton.mp4"),
               lambda p, m: progress(0.62 + 0.36 * p, m))
    finally:
        if os.path.exists(norm):
            os.remove(norm)
    res = dict(slot=slot, interactive=True, values=A["values"], metrics=A["metrics"], warnings=A["warnings"], meta=A["meta"])
    tmp = os.path.join(out_dir, "result.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(out_dir, "result.json"))   # 最后写，出现即代表这个视频位已完成
    return res
