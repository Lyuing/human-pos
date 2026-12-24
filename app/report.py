"""按动作汇总可追溯的测量值。缺少测量依据与缺少视频是两种独立状态。"""
from slots import SLOTS

from scoring import eligible, evaluate, scoring_enabled, QUALITY_VERSION

HIP_HEIGHT = "按髋部高度的第 5 和第 95 百分位定义 0% 和 100%。"
KNEE = "在正面或背面画面中计算髋、膝、踝投影角。伸直为 180°，向外偏加、向内偏减，取有效帧中位数。"


def restore_bend_score(result):
    """仅在读取旧版 short-2 侧弯结果时重算，不改写原文件。"""
    v = result["values"]
    left, right = v.get("left"), v.get("right")
    if (result.get("quality_version") != "short-2" or v.get("score_ok") is not False
            or v.get("difference") is not None
            or not all(isinstance(x, (int, float)) and 4 <= x <= 180 for x in (left, right))):
        return result
    # short-2 仅在单侧幅度通过检测后才保存该侧数值。
    diff = round(abs(left - right), 1)
    metrics = [dict(m, value=diff) if m["label"] == "左右相差" else m for m in result["metrics"]]
    return dict(result, values=dict(v, difference=diff, score_ok=True), metrics=metrics,
                warnings=["已使用保存的左右侧弯幅度重新计算，动作顺序和停顿不影响计分。"])


def reading(key, value, values):
    if key in {"forward", "trunk_lean_start", "trunk_lean_end", "trunk_flex", "trunk_mean_angle"}:
        return ("身体向前倾。" if value > 0 else "身体向后倾。") if value else "身体与画面竖直方向一致。"
    if key == "lateral":
        return ("身体向右倾。" if value > 0 else "身体向左倾。") if value else "身体没有明显侧倾。"
    if key == "level":
        return ("右肩较高。" if value > 0 else "左肩较高。") if value else "双肩在画面中等高。"
    if key == "pelvis_delay":
        return ("先前倾，再起身。" if value > 0 else "髋部先上升，身体随后前倾。") if value else "前倾和起身几乎同时开始。"
    if key == "difference" and all(k in values for k in ("left", "right")):
        delta = values["right"] - values["left"]
        return ("右侧弯得更多。" if delta > 0 else "左侧弯得更多。") if delta else "两侧幅度相同。"
    return {
        "arm_elev_max": "手臂自然下垂约为 0°，平举约为 90°，向上举直约为 180°。",
        "rise_time": "从离开坐姿到接近站直所用的时间。",
        "fall_time": "从开始下坐到接近坐稳所用的时间。",
        "trunk_range": "数值越大，这次走路时身体前后摆动的幅度越大。",
        "cadence": "按这段路的步速估算每分钟走多少步。",
        "flex": "从起始站姿向前弯了多少，包含髋部动作。",
        "return_error": "越接近 0°，结束时越接近开始的站姿。",
        "left": "从站立位置向本人左侧弯的幅度。",
        "right": "从站立位置向本人右侧弯的幅度。",
    }.get(key, "")


def build_report(results, slot_state, *, include_optional=False):
    enabled = scoring_enabled()
    measured = {}
    approved = {}

    def measure(slot, label, key, unit, hint):
        state, note, value = "ok", "", None
        if slot in results:
            value = results[slot]["values"].get(key)
            if key == "trunk_lean_end" and results[slot]["values"].get("complete") is False:
                value = None
            if value is not None:
                if key in ("trunk_flex", "trunk_mean_angle"):
                    value = round(value - 90, 2)
                name = "walk_lean" if key == "trunk_mean_angle" else key
                measured[name] = value
                note = reading(key, value, measured)
                if enabled and eligible(slot, results[slot]):
                    approved[name] = value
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
        return dict(slot=slot, key=key, label=label, unit=unit, value=value, state=state, hint=hint, note=note)

    def section(slot, items):
        return dict(key=slot, title=SLOTS[slot]["title"], items=items)

    arm = [
        measure("arm_down", "手臂抬升角", "arm_elev_max", "°", "肩腕连线相对竖直向下的角度，取第 95 百分位。"),
        measure("arm_down", "放臂开始时前倾", "trunk_lean_start", "°", "放臂起始约 0.3 秒的平均前倾角。"),
        measure("arm_down", "放臂结束时前倾", "trunk_lean_end", "°", "放臂结束前约 0.3 秒的平均前倾角。"),
    ]
    sit = [
        measure("sit_stand", "起身时间", "rise_time", "秒", HIP_HEIGHT + "取髋部从 10% 上升到 90% 的用时。"),
        measure("sit_stand", "坐下时间", "fall_time", "秒", HIP_HEIGHT + "取髋部从 90% 下降到 10% 的用时。"),
        measure("sit_stand", "起身最大前倾", "trunk_flex", "°", "直立为 0°，取起身阶段前倾峰值。"),
        measure("sit_stand", "前倾与髋部上升时差", "pelvis_delay", "秒", "正数表示先前倾，负数表示髋部先升高。"),
    ]
    side = [
        measure("walk_side", "平均前倾", "trunk_mean_angle", "°", "直立为 0°，沿行进方向倾斜为正。"),
        measure("walk_side", "前倾变化范围", "trunk_range", "°", "步行期间最大前倾角减去最小前倾角。"),
        measure("walk_side", "步频", "cadence", "步/分", "用 60 除以相邻步点的平均间隔秒数。"),
    ]
    flex = [
        measure("flex_side", "站立前倾", "forward", "°", "开头站姿肩髋线相对竖直线的角度，前倾为正。"),
        measure("flex_side", "弯腰幅度", "flex", "°", "相对开头站姿，取约 0.25 秒持续窗口内的最大前倾幅度。"),
        measure("flex_side", "回正偏差", "return_error", "°", "末尾半秒站姿与开头的倾角差，取绝对值。"),
    ]
    bend = [
        measure("bend_front", "站立侧倾", "lateral", "°", "双肩中点与双髋中点连线偏离竖直的角度，向本人右侧为正。"),
        measure("bend_front", "双肩倾角", "level", "°", "双肩连线相对水平线的角度，右肩高为正。"),
        measure("bend_front", "向左侧弯", "left", "°", "相对开始站姿的左倾幅度。"),
        measure("bend_front", "向右侧弯", "right", "°", "相对开始站姿的右倾幅度。"),
        measure("bend_front", "左右相差", "difference", "°", "左右侧弯幅度差的绝对值。"),
    ]
    sections = [section("arm_down", arm), section("sit_stand", sit), section("walk_side", side),
                section("flex_side", flex), section("bend_front", bend)]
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
    dims, score = evaluate(approved) if enabled else ([], {"value": None})
    score["enabled"] = enabled
    score["issues"] = {}
    observations = []
    if enabled:
        outdated = [SLOTS[k]["title"] for k in SLOTS if k != "walk_front" and k in results
                    and results[k].get("quality_version") != QUALITY_VERSION]
        if outdated:
            observations.append("、".join(outdated) + "为历史结果，仅展示测量值，试算需重新上传。")
        needed = {key for dim in dims for key in dim["missing"]}
        for group in sections:
            slot = group["key"]
            if slot == "walk_front":
                continue
            if slot not in results:
                state = slot_state.get(slot, {}).get("status")
                action = {"queued": "排队中", "running": "分析中", "uploaded": "请开始分析",
                          "error": "分析失败，请重新上传"}.get(state, "请补传视频")
            elif group["title"] in outdated:
                action = "历史结果仅供查看，请重新上传视频。"
            elif not eligible(slot, results[slot]):
                reason = "".join(results[slot].get("warnings", []))
                action = "请补拍。" + (reason or SLOTS[slot]["tips"][-1])
            else:
                gaps = [i["label"] for i in group["items"] if i["key"] in needed]
                if not gaps:
                    continue
                action = "未测得" + "、".join(gaps) + "，请检查视频后补拍"
            if slot in results:
                keys = {"walk_lean" if i["key"] == "trunk_mean_angle" else i["key"] for i in group["items"]}
                score["issues"][slot] = dict(title=group["title"], message=action,
                    status="需重传" if group["title"] in outdated else "需补拍",
                    dimensions=[d["label"] for d in dims if keys.intersection(d["missing"])])
            score["feedback"].append((group["title"], action))
    if all(k in measured for k in ("difference", "left", "right")):
        observations.append(f"左弯 {measured['left']}°，右弯 {measured['right']}°，相差 {measured['difference']}°。"
                            + reading("difference", measured["difference"], measured))
    if "return_error" in measured:
        observations.append(f"弯腰后回到站姿，与开始相差 {measured['return_error']}°。")
    if "pelvis_delay" in measured:
        delay = measured["pelvis_delay"]
        first = "身体先前倾" if delay > 0 else "髋部先上升"
        observations.append(f"起身时{first}，相差 {abs(delay)} 秒。" if delay else "前倾与髋部上升几乎同时发生。")
    return dict(sections=sections, missing=missing, dims=dims, score=score, observations=observations)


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
