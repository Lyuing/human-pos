"""单个视频位的完整流程：预处理 → 关键点 → 指标 → 曲线图 → 骨骼线视频 → result.json"""
import json
from charts import chart_data
from scoring import QUALITY_VERSION
import os

from functools import partial
import bends
import walk_side, walk_front, sit_stand, arm_down
from common import extract, normalize, render

ACTIONS = {"flex_side": partial(bends.analyse, front=False),
           "bend_front": partial(bends.analyse, front=True),
           "walk_side": walk_side.analyse, "walk_front": walk_front.analyse, "sit_stand": sit_stand.analyse, "arm_down": arm_down.analyse}


def run_slot(slot, video_path, out_dir, progress):
    os.makedirs(out_dir, exist_ok=True)
    analyse = ACTIONS[slot]
    norm = os.path.join(out_dir, "_norm.mp4")
    try:
        progress(0.02, "正在预处理视频")
        normalize(video_path, norm)
        progress(0.08, "正在识别人体关键点")
        lms, fps, W, H = extract(norm, lambda p, m: progress(0.08 + 0.5 * p, m))
        progress(0.6, "正在计算指标")
        A = analyse(lms, fps, W, H)
        with open(os.path.join(out_dir, "chart.json"), "w", encoding="utf-8") as f:
            json.dump(chart_data(slot, A["S"]), f, allow_nan=False, ensure_ascii=False)
        render(norm, lms, A["valid"], A["hud"], fps, os.path.join(out_dir, "skeleton.mp4"),
               lambda p, m: progress(0.62 + 0.36 * p, m))
    finally:
        if os.path.exists(norm):
            os.remove(norm)
    res = dict(quality_version=QUALITY_VERSION, slot=slot, interactive=True, values=A["values"], metrics=A["metrics"], warnings=A["warnings"], meta=A["meta"])
    tmp = os.path.join(out_dir, "result.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(out_dir, "result.json"))   # 最后写，出现即代表这个视频位已完成
    return res
