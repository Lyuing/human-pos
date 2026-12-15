"""把已完成的各视频位结果合成报告：每个报告项给出 值 + 状态。

状态：
  ok          有值
  need_video  还没传对应视频
  pending     视频已传，等分析
  failed      视频分析失败（原因在 note）
  unmeasured  视频分析了，但这段视频得不到该值
  no_formula  现有技术下视频算不出，暂时留空（原因在 note）
"""
from norms import (BANDS, HEAD_ANGLE, KNEE_ROM, LEG_ANGLE_DIFF, MIN_COMPONENTS, RISE_CV, RISE_TIME, TRUNK_DEV,
                   WEIGHTS, band, lin)
from slots import SLOTS

NO_PELVIS = "需要骨盆标记点（髂前/髂后上棘）。当前 MediaPipe 只有髋关节点，算不出；要换带骨盆点的姿态模型，并由医院给出计算口径"
NO_SPINE = "需要脊柱多点（如 C7、T12、L5）。当前模型没有；要换带脊柱点的姿态模型，并由医院给出曲度口径"


def build_report(results, slot_state):
    def val(slot, key):
        r = results.get(slot)
        return None if r is None else r["values"].get(key)

    def item(label, unit, slot, value=None, hint="", blank=None):
        d = dict(label=label, unit=unit, slot=slot, value=None, state="ok", hint=hint, note="")
        if blank:
            d.update(state="no_formula", note=blank)
        elif slot not in results:
            st = slot_state.get(slot, {}).get("status", "empty")
            if st == "error":
                d.update(state="failed", note=slot_state[slot].get("message", ""))
            elif st in ("uploaded", "queued", "running"):
                d["state"] = "pending"
            else:
                d["state"] = "need_video"
        elif value is None:
            d.update(state="unmeasured", note="视频已分析，但这段视频得不到该值，见该视频的提示")
        else:
            d["value"] = value
        return d

    arm = [item(f"{n}{k}", "", "arm_down", blank=b) for n, b in (("骨盆前倾", NO_PELVIS), ("胸椎曲度", NO_SPINE))
           for k in ("起始值", "结束值", "最大值")]
    sit = [
        item("起身时间", "s", "sit_stand", val("sit_stand", "rise_time"), "髋高 10%→90%，多次取中位数"),
        item("坐下时间", "s", "sit_stand", val("sit_stand", "fall_time"), "髋高 90%→10%"),
        item("站立骨盆", "°", "sit_stand", blank=NO_PELVIS),
        item("坐下骨盆", "°", "sit_stand", blank=NO_PELVIS),
        item("躯干前倾", "°", "sit_stand", val("sit_stand", "trunk_flex"), "90° + 起身中前倾峰值（90° 为直立）"),
        item("骨盆延迟", "s", "sit_stand", val("sit_stand", "pelvis_delay"), "躯干开始前倾 → 髋开始上升，躯干先动为正"),
    ]
    walk = [
        item("左腿角度", "°", "walk_front", val("walk_front", "knee_angle_L"), "膝外侧角：>180° 膝外凸，<180° 膝内扣"),
        item("右腿角度", "°", "walk_front", val("walk_front", "knee_angle_R"), "同上"),
        item("骨盆幅度", "%躯干长", "walk_side", val("walk_side", "pelvis_amp"), "髋垂直起伏 / 躯干长"),
        item("颈肩距离", "躯干长", "walk_side", val("walk_side", "neck_shoulder"), "耳相对肩的水平前移 / 躯干长，前伸为正"),
        item("躯干平均", "°", "walk_side", val("walk_side", "trunk_mean_angle"), "90° 为直立，>90° 为前倾"),
        item("头部前伸", "°", "walk_side", val("walk_side", "head_angle"), "耳-肩连线与水平线夹角，越小前伸越多"),
    ]
    sections = [dict(key="arm_down", title="单臂放下", items=arm),
                dict(key="sit_stand", title="坐到站", items=sit),
                dict(key="walk", title="行走", items=walk)]

    # ---- 分项得分（占位公式）
    ws, wf, ss = results.get("walk_side"), results.get("walk_front"), results.get("sit_stand")
    posture = None
    if ws:
        parts = [lin(abs(ws["values"]["trunk_mean_angle"] - 90), **TRUNK_DEV) if ws["values"].get("trunk_mean_angle") is not None else None,
                 lin(ws["values"].get("head_angle"), **HEAD_ANGLE)]
        parts = [p for p in parts if p is not None]
        posture = round(sum(parts) / len(parts), 1) if parts else None
    lumbar = None
    if ss and ss["values"].get("rise_time") is not None:
        lumbar = lin(ss["values"]["rise_time"], **RISE_TIME)
        if ss["values"].get("rise_cv") is not None:
            lumbar = round(0.7 * lumbar + 0.3 * lin(ss["values"]["rise_cv"], **RISE_CV), 1)
    thigh_parts = []
    if ws and ws["values"].get("knee_rom_near") is not None:
        thigh_parts.append((0.6, lin(ws["values"]["knee_rom_near"], **KNEE_ROM)))
    if wf and wf["values"].get("knee_angle_diff") is not None:
        thigh_parts.append((0.4, lin(wf["values"]["knee_angle_diff"], **LEG_ANGLE_DIFF)))
    thigh = round(sum(w * s for w, s in thigh_parts) / sum(w for w, _ in thigh_parts), 1) if thigh_parts else None

    def dim(key, label, value, slots, formula, blank=None):
        d = dict(key=key, label=label, value=value, state="ok" if value is not None else "need_video",
                 slots=slots, formula=formula, note="")
        if blank:
            d.update(state="no_formula", note=blank)
        elif value is None:
            miss = [s for s in slots if s not in results]
            if not miss:
                d["state"] = "unmeasured"
            elif all(slot_state.get(s, {}).get("status") == "error" for s in miss):
                d.update(state="failed", note=slot_state[miss[0]].get("message", ""))
            else:
                d["state"] = "need_video"
        return d

    dims = [
        dim("pelvic_ant", "骨盆前倾", None, [], "", NO_PELVIS),
        dim("pelvic_post", "骨盆后倾", None, [], "", NO_PELVIS),
        dim("lumbar", "腰肌力量（代理）", lumbar, ["sit_stand"], "起身时间 70% + 多次起身一致性 30%（占位阈值）"),
        dim("thigh", "大腿柔韧（代理）", thigh, ["walk_side", "walk_front"], "近侧膝活动范围 60% + 左右腿角度差 40%（占位阈值）"),
    ]
    if thigh is not None and len(thigh_parts) == 1:
        dims[3]["note"] = "只用了一类行走视频：" + ("缺正面/背面行走，左右对称性未计入" if ws else "缺侧面行走，膝活动范围未计入")

    comps = {"姿态": posture, "腰肌力量（代理）": lumbar, "大腿柔韧（代理）": thigh}
    use = {k: v for k, v in comps.items() if v is not None}
    src = {"姿态": {"walk_side"}, "腰肌力量（代理）": {"sit_stand"},
           "大腿柔韧（代理）": ({"walk_side"} if ws and ws["values"].get("knee_rom_near") is not None else set()) |
                              ({"walk_front"} if wf and wf["values"].get("knee_angle_diff") is not None else set())}
    used_slots = set().union(*[src[k] for k in use]) if use else set()
    score = dict(value=None, label=None, partial=False, basis=list(use), note="")
    if len(use) >= MIN_COMPONENTS and len(used_slots) >= MIN_COMPONENTS:
        tw = sum(WEIGHTS[k] for k in use)
        score["value"] = round(sum(WEIGHTS[k] * v for k, v in use.items()) / tw)
        score["label"] = band(score["value"])
        score["partial"] = len(use) < len(comps)
        score["note"] = "按已有的 %d 项加权平均" % len(use) + ("，不完整，补齐视频后会变化" if score["partial"] else "")
    else:
        score["note"] = "总分需要至少 2 类不同的视频（目前 %d 类有数据）；只靠一段视频算出的总分没有参考价值" % len(used_slots)
    score["components"] = comps

    # ---- 缺漏
    pending_labels = {s: [] for s in SLOTS}
    for sec in sections:
        for it in sec["items"]:
            if it["state"] in ("need_video", "pending", "failed", "unmeasured"):
                pending_labels[it["slot"]].append(it["label"])
    for d in dims:
        if d["state"] != "no_formula":
            for s in d["slots"]:
                if s not in results:
                    pending_labels[s].append(d["label"])
    if "姿态" not in use and "walk_side" not in results:
        pending_labels["walk_side"].append("总分（姿态分项）")
    pending_labels["arm_down"].append("躯干前倾、胸背弯曲的参考量（可选，不替代报告里的骨盆前倾和胸椎曲度）")
    missing = []
    for s, info in SLOTS.items():
        if s in results:
            continue
        st = slot_state.get(s, {})
        labels = list(dict.fromkeys(pending_labels[s]))
        if labels:
            missing.append(dict(slot=s, title=info["title"], status=st.get("status", "empty"), message=st.get("message", ""),
                                items=labels, optional=(s == "arm_down")))
    blank = list(dict.fromkeys(it["label"] for sec in sections for it in sec["items"] if it["state"] == "no_formula"))
    return dict(sections=sections, dims=dims, score=score, missing=missing, blank=blank,
                blank_note="原因：" + NO_PELVIS + "；" + NO_SPINE + "。",
                formula_note="评分阈值与权重全是占位值（见 norms.py），不是医院常模；换成医院口径后分数才有临床意义。")
