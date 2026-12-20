"""按动作汇总可追溯的测量值。缺少测量依据与缺少视频是两种独立状态。"""
from slots import SLOTS

PELVIS = "缺少髂前、髂后上棘标记，无法确定骨盆倾角。"
SPINE = "缺少胸椎沿线的多个定位点，无法测量曲度。"
HIP_HEIGHT = "按髋部高度的第 5 和第 95 百分位定义 0% 和 100%。"
KNEE = "在正面或背面画面中计算髋、膝、踝投影角。伸直为 180°，向外偏加、向内偏减，取有效帧中位数。"


def build_report(results, slot_state, *, include_optional=False):
    def measure(slot, label, key, unit, hint):
        state, note, value = "ok", "", None
        if slot in results:
            value = results[slot]["values"].get(key)
            if value is None:
                state, note = "unmeasured", "该视频未取得有效值，请查看视频分析提示。"
        else:
            status = slot_state.get(slot, {}).get("status")
            if status == "error":
                state, note = "failed", slot_state[slot].get("message", "")
            elif status in ("uploaded", "queued", "running"):
                state = "pending"
            else:
                state = "need_video"
        return dict(slot=slot, label=label, unit=unit, value=value, state=state, hint=hint, note=note)

    def unavailable(label, reason):
        return dict(label=label, value=None, state="no_formula", note=reason, hint=reason, unit="", slot=None)

    def section(slot, items):
        return dict(key=slot, title=SLOTS[slot]["title"], items=items)

    arm = [measure("arm_down", "手臂抬升角（P95）", "arm_elev_max", "°",
                   "取活动幅度较大一侧，计算肩到腕的连线与竖直向下方向的夹角，取第 95 百分位。")]
    for label, key, window in [("起始", "start", "起点后约 0.3 秒的均值"),
                               ("结束", "end", "终点前约 0.3 秒的均值"),
                               ("最大", "max", "动作区间内的最大值")]:
        arm.append(measure("arm_down", "躯干前倾 · " + label, "trunk_lean_" + key, "°",
                           "肩髋连线相对竖直的倾角，前倾为正。取" + window +
                           "。抬升角达到 P95 的 80% 后至降到 20% 为动作区间，未降到时取片尾。"))
    arm.extend(unavailable(name + " · " + phase, reason)
               for name, reason in (("骨盆前倾", PELVIS), ("胸椎曲度", SPINE))
               for phase in ("起始", "结束", "最大"))

    sit = [
        measure("sit_stand", "起身时间", "rise_time", "s", HIP_HEIGHT + "髋高从 10% 上升至 90% 的耗时，多次取中位数。"),
        measure("sit_stand", "坐下时间", "fall_time", "s", HIP_HEIGHT + "髋高从 90% 下降至 10% 的耗时，多次取中位数。"),
        measure("sit_stand", "起身躯干方向角", "trunk_flex", "°",
                "肩髋连线直立记为 90°，前倾为正。取每次起身至其后 0.3 秒内的前倾峰值，中位数加 90°。"),
        measure("sit_stand", "前倾与髋部上升时差", "pelvis_delay", "s",
                "髋高升至 10% 的时刻减去躯干前倾达到本次增量 10% 的时刻。增量至少 8°，多次取中位数。正值表示先前倾。"),
        unavailable("站立骨盆角", PELVIS), unavailable("坐下骨盆角", PELVIS),
        unavailable("骨盆延迟", "无法识别骨盆旋转开始的时刻，髋部上升不能代替骨盆旋转。"),
    ]
    side = [
        measure("walk_side", "近侧膝角活动范围", "knee_rom_near", "°", "侧面行走区间内，近侧髋膝踝夹角的最大值减最小值。"),
        measure("walk_side", "远侧膝角活动范围", "knee_rom_far", "°", "同一行走区间内远侧髋膝踝夹角的极差。远侧腿可见度不足时留空。"),
        measure("walk_side", "躯干平均方向角", "trunk_mean_angle", "°", "行走中肩髋连线相对竖直的平均倾角加 90°，向行进方向倾斜为正。"),
        measure("walk_side", "耳肩倾角", "head_angle", "°", "肩到耳的连线与行进方向水平线的夹角，取行走区间均值。"),
        measure("walk_side", "耳肩水平偏移比", "neck_shoulder", "倍躯干长", "逐帧将耳相对肩的水平前移量除以肩髋距离，再取行走区间均值。"),
        unavailable("骨盆幅度", "未确定骨盆运动的测量方向与参考系，单侧髋点起伏不能代表骨盆运动。"),
        unavailable("颈肩距离", "缺少明确的颈部解剖定位点，耳肩偏移不能代替颈肩距离。"),
        unavailable("头部前伸角", "缺少第七颈椎定位点，无法按耳屏与第七颈椎连线测量。"),
    ]
    sections = [section("arm_down", arm), section("sit_stand", sit), section("walk_side", side)]
    if include_optional or "walk_front" in results or slot_state.get("walk_front", {}).get("status") not in (None, "empty"):
        sections.append(section("walk_front", [
            measure("walk_front", name + "膝外侧投影角", "knee_angle_" + key, "°", KNEE)
            for name, key in (("左", "L"), ("右", "R"))]))

    missing = []
    for group in sections:
        slot = group["key"]
        if slot in results:
            continue
        status = slot_state.get(slot, {})
        missing.append(dict(slot=slot, title=group["title"], optional=slot == "walk_front",
                            status=status.get("status", "empty"), message=status.get("message", ""),
                            items=[i["label"] for i in group["items"] if i["state"] != "no_formula"]))
    dims = [dict(label=name, value=None) for name in ("骨盆前倾", "骨盆后倾", "腰肌力量", "大腿柔韧")]
    return dict(sections=sections, missing=missing, dims=dims, score=dict(value=None, label=None))


def detail_metrics(metrics):
    """历史 result.json 沿用旧标签，读取时统一名称并剔除错误公式的结果。"""
    legacy = {
        "左腿角度": ("左膝外侧投影角", KNEE),
        "右腿角度": ("右膝外侧投影角", KNEE),
        "左右角度差": ("左右投影角差", "左右膝外侧投影角中位数之差的绝对值。"),
        "骨盆延迟": ("前倾与髋部上升时差", "髋高升至 10% 的时间减去前倾启动时间，多次取中位数。"),
        "胸背弯曲代理角 起始 / 结束 / 最大": ("耳肩髋偏折角 起始 / 结束 / 最大", "180° 减耳肩髋夹角，不能反映胸椎实际曲度。"),
        "手臂抬升角峰值": ("手臂抬升角（P95）", "肩腕线相对竖直向下的夹角取第 95 百分位。"),
        "步频": ("步频", "60 除以相邻步点的平均间隔秒数。"),
    }
    rows = []
    for metric in metrics:
        label = metric["label"]
        if label == "骨盆垂直起伏":
            continue
        if label in legacy:
            name, hint = legacy[label]
            metric = dict(metric, label=name, hint=hint)
        rows.append(metric)
    return rows
