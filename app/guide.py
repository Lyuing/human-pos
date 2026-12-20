"""报告说明与实际报告共用指标名称、计算口径和不可测原因。"""
from report import build_report

# 仅在单段视频详情中显示的补充量。重复的报告项只列一次。
DETAILS = {
    "arm_down": [
        ("耳肩髋偏折角 · 起始 / 结束 / 最大", "180° 减耳肩髋夹角。取动作首尾约 0.3 秒均值和区间最大值，不能代替胸椎曲度。"),
    ],
    "sit_stand": [
        ("完整起立次数", "统计髋高从 10% 升至 90% 的完整区间，单次耗时限定在 0.25 至 8 秒。"),
        ("起身时间变异系数", "至少完成 3 次起身。起身耗时的标准差 ÷ 平均耗时 × 100%。"),
    ],
    "walk_side": [
        ("检测到的步点数", "统计双踝水平位置差曲线的波峰和波谷，估计步点数。"),
        ("步频", "60 ÷ 相邻步点的平均间隔秒数。至少需要 3 个步点。"),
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

SCORE_REASONS = {
    "骨盆前倾": "缺少骨盆倾角、医院对前倾控制能力的评价标准及参考范围。",
    "骨盆后倾": "缺少骨盆后倾轨迹、动作分段标准和对应的评分规则。",
    "腰肌力量": "起身速度无法单独反映腰肌力量。缺少专项肌力测量结果和医院评分标准。",
    "大腿柔韧": "步行膝角无法单独确定柔韧性。缺少专项活动度测试和医院评分标准。",
}

INTERPRETATION = [
    ("四维雷达图及分项解读", "四项得分尚未建立，缺少可比较的分值和分级标准。"),
    ("整体表现与总结", "缺少经过验证的综合评价规则和专业复核，暂不推断病因或风险。"),
    ("治疗与康复建议", "缺少病史、查体结果和医生评估。需由专业人员结合个体情况制定并审核。"),
    ("居家运动处方", "缺少个体禁忌、训练目标、强度及频次依据，需由专业人员确认。"),
]


def indicator_guide():
    report = build_report({}, {}, include_optional=True)
    rows = []
    for section in report["sections"]:
        slot = section["key"]
        for item in section["items"]:
            kind = "unsupported" if item["state"] == "no_formula" else "formula"
            rows.append(dict(group=section["title"], slot=slot, label=item["label"],
                             kind=kind, text=item["hint"]))
        for label, text in DETAILS[slot]:
            rows.append(dict(group=section["title"], slot=slot, label=label, kind="detail", text=text))
    scores = [(dim["label"] + "得分", SCORE_REASONS[dim["label"]]) for dim in report["dims"]]
    scores.extend([
        ("动作得分", "缺少经医院确认的分项权重、缺项处理规则和适用人群常模，不按已有项推算总分。"),
        ("动作评语", "未取得医院分级阈值和评语规则，暂不生成优秀、良好等评价。"),
    ])
    for group, kind, entries in [("得分与评语", "score", scores), ("解读与建议", "advice", INTERPRETATION)]:
        rows.extend(dict(group=group, label=label, kind=kind, text=text) for label, text in entries)
    return rows
