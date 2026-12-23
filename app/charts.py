"""Browser chart data, with timestamps relative to the start of the video."""
import math


def chart_data(slot, s):
    start, stop = s.get("w0", 0), s.get("w1", len(s["t"]))
    frames = range(start, stop)
    times = [float(s["t"][i]) for i in frames]

    def series(key, name, scale=1):
        values = []
        for i in frames:
            value = float(s[key][i]) * scale
            valid = "valid" not in s or s["valid"][i]
            values.append(round(value, 4) if valid and math.isfinite(value) else None)
        return dict(name=name, values=values)

    def panel(title, *lines, unit="°", **options):
        return dict(title=title, lines=lines, unit=unit, **options)

    lean = "躯干前倾（正值为前倾）"
    if slot == "walk_side":
        knees = [series("kneeN", s["nm"] + "腿（近侧）")]
        if s["far_ok"]:
            knees.append(series("kneeF", s["fm"] + "腿（远侧）"))
        panels = [
            panel("膝角（180° 为伸直）", *knees),
            panel("躯干前倾（沿行进方向为正）", series("trunk", "躯干前倾"), baseline=0),
            panel("双踝水平间距与步点", series("ank_sep", "间距"), unit="px",
                  steps=[int(i - start) for i in s["steps"] if start <= i < stop]),
        ]
    elif slot in ("flex_side", "bend_front"):
        title = "躯干侧倾（本人右侧为正）" if slot == "bend_front" else lean
        panels = [panel(title, series("lean", "躯干倾角"), baseline=0)]
    elif slot == "walk_front":
        panels = [panel("膝外侧角（>180° 外凸，<180° 内扣）", series("angL", "左腿"),
                        series("angR", "右腿"), scatter=True, baseline=180)]
    elif slot == "sit_stand":
        bands = [[float(a / s["fps"]), float(b / s["fps"]), label]
                 for key, label in (("rises", "起身"), ("falls", "坐下")) for a, b in s[key]]
        panels = [panel("髋高（0% 坐，100% 站）", series("u", "髋高", 100), unit="%", bands=bands),
                  panel(lean, series("lean", "躯干前倾"), baseline=0)]
    elif slot == "arm_down":
        bands = [[times[s["ia"]], times[s["ib"]], "下放"]]
        panels = [panel(title, series(key, label), bands=bands) for key, label, title in (
            ("elev", "手臂抬升角", "手臂抬升角（肩腕线相对竖直向下的夹角取第 95 百分位）"),
            ("lean", "躯干前倾", lean),
            ("kyph", "耳肩髋偏折角", "耳肩髋偏折角（180° − 耳肩髋夹角）"))]
    else:
        raise ValueError(slot)
    return dict(times=times, panels=panels)
