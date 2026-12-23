"""短视频侧面前屈、正面侧屈。自然站姿取自片头。"""
import numpy as np
from common import longest_run, num, require_detected, smooth


def analyse(lms, fps, W, H, *, front):
    require_detected(lms)
    n = len(lms)
    if n < 3 * fps:
        raise ValueError("请拍完整动作，先站稳 1 秒，结束后再站稳 1 秒")
    base = slice(round(.15 * fps), round(.95 * fps))
    if front:
        ids = [11, 12, 23, 24]
        sh = lms[:, [11, 12], :2].mean(axis=1)
        hip = lms[:, [23, 24], :2].mean(axis=1)
    else:
        ids = max(([11, 23], [12, 24]), key=lambda pair:
                  (lms[:, pair, 2] >= .6).all(axis=1).sum())
        sh, hip = (lms[:, i, :2] for i in ids)
    pts = lms[:, ids]
    valid = (np.isfinite(pts).all(axis=(1, 2)) & (pts[:, :, 2] >= .6).all(axis=1)
             & (pts[:, :, :2] >= 0).all(axis=(1, 2))
             & (pts[:, :, :2] < [W, H]).all(axis=(1, 2)))
    length = np.linalg.norm(sh - hip, axis=1)
    valid &= length >= 50
    if valid[base].mean() < .85:
        raise ValueError("开头肩或髋不清楚，请靠近一些，站稳 1 秒再开始")
    scale = np.median(length[base][valid[base]])
    width = lms[:, 12, 0] - lms[:, 11, 0]
    spread = np.nanmedian(width[base])
    if front:
        if not np.isfinite(spread) or abs(spread) < .4 * scale:
            raise ValueError("请正对镜头拍左右侧弯，露出双肩")
        direction = np.sign(spread)
        valid &= (width / spread > .65) & (width / spread < 1.35)
    else:
        nose = lms[base, 0]
        visible = (nose[:, 2] > .5) & valid[base]
        facing = np.median((nose[:, 0] - sh[base, 0])[visible]) if visible.any() else 0
        if abs(spread) > .45 * scale or not np.isfinite(facing) or abs(facing) < .04 * scale:
            raise ValueError("请正侧面站立，开头平视前方，露出面部和肩髋")
        direction = np.sign(facing)

    # 长遮挡不跨段拼接，短缺口只用于平滑，不纳入统计。
    gap_start, gap_end = longest_run(~valid)
    if valid.mean() < .9 or gap_end - gap_start > 2:
        raise ValueError("肩髋被遮挡或身体转动，请保持同一朝向重拍")
    angle = np.degrees(np.arctan2(direction * (sh[:, 0] - hip[:, 0]), hip[:, 1] - sh[:, 1]))
    angle = smooth(np.where(valid, angle, np.nan), 7)
    start = angle[base][valid[base]]
    if np.ptp(start) > 5 or abs(np.median(start)) > 30:
        raise ValueError("片头不够稳定，请先自然站立 1 秒再动")
    initial = np.median(start)
    delta = angle - initial
    window = max(3, round(.25 * fps))
    slices = np.lib.stride_tricks.sliding_window_view(delta, window)
    good = np.lib.stride_tricks.sliding_window_view(valid, window).all(axis=1)
    centers = np.arange(len(slices)) + window // 2
    good &= centers >= base.stop
    if not good.any():
        raise ValueError("没有清晰的动作片段，请重拍")
    med = np.median(slices, axis=1)
    warnings, values, metrics = [], {}, []

    def add(key, label, v, hint):
        values[key] = num(v, 1)
        metrics.append(dict(group="左右侧弯" if front else "弯腰回正", label=label,
                            value=values[key], unit="°", hint=hint))

    def peak(sign):
        idx = np.argmax(np.where(good, med * sign, -np.inf))
        return med[idx] * sign, centers[idx]

    right, ri = peak(1)
    if front:
        left, li = peak(-1)
        level = np.degrees(np.arctan2(lms[:, 11, 1] - lms[:, 12, 1], abs(width)))
        add("lateral", "站立侧倾", initial, "向本人右侧为正")
        add("level", "双肩倾角", np.median(level[base][valid[base]]), "右肩高为正")
        add("left", "向左侧弯", left if left >= 4 else None, "相对站姿的左倾幅度")
        add("right", "向右侧弯", right if right >= 4 else None, "相对站姿的右倾幅度")
        complete = min(left, right) >= 4 and abs(ri - li) >= .5 * fps
        add("difference", "左右相差", abs(left-right) if complete else None, "左右幅度差的绝对值")
        if not complete:
            warnings.append("未分辨出两侧完整动作，请先向左弯，回正后再向右弯。")
    else:
        end = slice(-round(.5 * fps), None)
        tail = delta[end][valid[end]]
        returned = (ri < n - .5 * fps and len(tail) >= .4 * fps
                    and np.ptp(tail) <= 4 and abs(np.median(tail)) < right / 2)
        add("forward", "站立前倾", initial, "直立为 0°，前倾为正")
        add("flex", "弯腰幅度", right if right >= 4 else None, "相对初始站姿的前倾幅度")
        add("return_error", "回正偏差", abs(np.median(tail)) if returned and right >= 4 else None,
            "与开始站姿的角度差")
        if values["return_error"] is None:
            warnings.append("未分辨出完整弯腰回正，请弯腰后站稳 1 秒再结束。")
    label = "侧倾（右为正）" if front else "前倾"
    return dict(values=values, metrics=metrics, warnings=warnings, valid=valid,
                meta=dict(fps=num(fps), frames=n, size=[W, H], valid_frames=int(valid.sum())),
                S=dict(t=np.arange(n)/fps, lean=angle, valid=valid),
                hud=lambda i: [f"{label} {angle[i]:.1f}°"])
