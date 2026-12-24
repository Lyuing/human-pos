"""报告说明与实际报告共用指标名称、计算口径和不可测原因。"""
from report import build_report

# 仅在单段视频详情中显示的补充量。重复的报告项只列一次。
DETAILS = {
    "arm_down": [
        ("耳肩髋偏折角 · 起始 / 结束 / 最大", "180° 减耳肩髋夹角。取动作首尾约 0.3 秒均值和区间最大值，不能代替胸椎曲度。"),
    ],
    "sit_stand": [
        ("髋部上升次数", "统计髋高从 10% 升至 90% 的完整区间，单次耗时限定在 0.25 至 8 秒。"),
        ("起身时间变异系数", "至少完成 3 次起身。起身耗时的标准差 ÷ 平均耗时 × 100%。"),
    ],
    "walk_side": [
        ("检测到的步点数", "统计双踝水平位置差曲线的波峰和波谷，估计步点数。"),
        ("步间隔变异系数", "步间隔标准差 ÷ 平均间隔 × 100%。至少需要 3 个步点。"),
        ("行走速度", "双髋中心水平净位移 ÷ 肩髋距离中位数 ÷ 行走时长，单位为躯干长/秒。"),
        ("近侧膝角均值", "对行走区间的近侧髋膝踝夹角取平均。"),
        ("近侧腿最大屈曲（最小膝角）", "取行走区间内近侧髋膝踝夹角的最小值。"),
        ("左右膝活动范围差异", "两侧膝角活动范围之差的绝对值 ÷ 两侧均值 × 100%。远侧腿遮挡时留空。"),
        ("躯干前倾均值", "躯干平均方向角减 90°，直立为 0°。"),
        ("躯干前倾变化范围", "行走时躯干前倾角的最大值减最小值。"),
        ("耳肩水平偏移", "耳肩水平偏移比 × 100%，以躯干长度为单位。"),
    ],
    "walk_front": [
        ("左右投影角差", "左右膝外侧投影角中位数之差的绝对值。"),
    ],
}

def indicator_guide():
    report = build_report({}, {}, include_optional=True)
    rows = []
    for section in report["sections"]:
        slot = section["key"]
        for item in section["items"]:
            kind = "unsupported" if item["state"] == "no_formula" else "formula"
            rows.append(dict(group=section["title"], slot=slot, label=item["label"],
                             kind=kind, text=item["hint"]))
        for label, text in DETAILS.get(slot, []):
            rows.append(dict(group=section["title"], slot=slot, label=label, kind="detail", text=text))
    if not report["score"]["enabled"]:
        return rows
    scores = [(d["label"] + "（" + str(d["weight"]) + "%）", d["hint"]) for d in report["dims"]]
    scores.extend([
        ("动作表现参考分", report["score"]["bands"] + "仅六项齐全时加权求和。接近程度按 100 × (1 − 绝对偏差 ÷ 尺度) 计算，最低 0 分。所有尺度仅用于试算，不是健康标准。"),
        ("本次观察", "表现较好列出得分至少 75 的前两项，需关注列出低于 75 的项目。缺项不参与评价。"),
    ])
    rows.extend(dict(group="得分与评语", label=label, kind="score", text=text) for label, text in scores)
    return rows
