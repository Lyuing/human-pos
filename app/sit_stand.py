"""坐到站（侧面）。

定义（假定口径，待医院确认）：
  髋高 u：近侧髋的高度，按本视频坐姿=0、站姿=1 归一化。
  起身时间：u 从 10% 升到 90% 的时间；坐下时间：u 从 90% 降到 10% 的时间；多次取中位数。
  躯干前倾：起身过程中躯干前倾峰值，报告值 = 90° + 峰值（90° 为直立，与样例数值一致的约定）。
  前倾与髋部上升时差：躯干开始前倾 → 髋开始上升（u 过 10%）的时间差，躯干先动为正。
  站立骨盆 / 坐下骨盆：需要骨盆标记点，MediaPipe 只有髋关节点，不输出。
"""
import numpy as np

from common import (L, SIDES, angle3, crossings, num, pick_near, require_detected, smooth)


def _pairs(starts, ends, lo_s, hi_s, fps):
    """把每个"完成点"配到它之前最近的"开始点"，一个开始点只用一次，并按时长过滤。"""
    out = []
    for t1 in ends:
        c = starts[starts < t1]
        if not len(c):
            continue
        t0 = c[-1]
        if out and out[-1][0] == t0:
            continue
        if lo_s <= (t1 - t0) / fps <= hi_s:
            out.append((t0, t1))
    return out


def _verified_cycle(rises, falls, u, h, leg, valid, fps, width, height):
    # 短协议只对单次完整动作试算，避免把不同轮次的起落时间配在一起。
    if len(rises) != 1 or len(falls) != 1:
        return False
    (a, b), (c, d) = rises[0], falls[0]
    hold = int(np.ceil(.5 * fps))
    if not a < b < c < d or c - b < hold:
        return False
    clear = (valid & np.isfinite(leg).all(axis=(1, 2))
             & (leg[:, :, 2] >= .6).all(axis=1)
             & (leg[:, :, :2] >= 0).all(axis=(1, 2))
             & (leg[:, :, :2] < [width, height]).all(axis=(1, 2)))
    cycle = slice(max(0, int(a) - hold + 1), int(d) + 1 + hold)
    if not clear[cycle].all():
        return False
    hip, knee, ankle = leg[:, :, :2].transpose(1, 0, 2)
    if any(np.any(np.linalg.norm(segment[cycle], axis=1) < 1)
           for segment in (hip - knee, ankle - knee)):
        return False
    angles = angle3(hip, knee, ankle)
    before = slice(max(0, int(a)+1-hold), int(a)+1)
    middle = slice(int(b)+1, int(c)+1)
    after = slice(int(d)+1, int(d)+1+hold)
    for span, standing in ((before, False), (middle, True), (after, False)):
        if len(u[span]) < hold or not clear[span].all():
            return False
        if not np.all(u[span] >= .9 if standing else u[span] <= .1):
            return False
        if np.ptp(h[span]) > .15:
            return False
    top = np.median(angles[middle])
    return (top >= 150 and all(
        np.median(h[middle]) - np.median(h[seat]) >= .30
        and top - np.median(angles[seat]) >= 20 for seat in (before, after)))


def analyse(lms, fps, W, H):
    T = len(lms)
    require_detected(lms)
    near, far, vis = pick_near(lms)
    N = SIDES[near]
    P = lambda i: lms[:, int(i), :2]
    V = lambda i: lms[:, int(i), 2]
    core = np.min([V(N["hip"]), V(N["knee"]), V(N["sh"])], axis=0)
    valid = np.isfinite(core) & (core > 0.5)
    if valid.sum() < 30:
        raise ValueError("可用画面太少：请侧面拍摄、全身入镜，并保证坐到站动作完整")
    sh, hp = P(N["sh"]), P(N["hip"])
    torso = float(np.nanmedian(np.linalg.norm(sh - hp, axis=1)[valid]))
    nose_dx = (P(L.NOSE)[:, 0] - hp[:, 0])[valid]
    dirn = 1 if not np.isfinite(nose_dx).any() or np.nanmedian(nose_dx) >= 0 else -1

    wv = lambda x: np.where(valid, x, np.nan)
    h = smooth(wv(-hp[:, 1])) / torso
    lean = smooth(wv(np.degrees(np.arctan2((sh[:, 0] - hp[:, 0]) * dirn, hp[:, 1] - sh[:, 1]))))
    lo, hi = np.percentile(h[valid], 5), np.percentile(h[valid], 95)
    rng = hi - lo
    if rng < 0.3:
        raise ValueError("没有检测到完整的起立动作：请让人物从坐姿起立站直，侧面全身入镜")
    u = np.clip((h - lo) / rng, -0.2, 1.2)

    rises = _pairs(crossings(u, 0.1, True), crossings(u, 0.9, True), 0.25, 8, fps)
    falls = _pairs(crossings(u, 0.9, False), crossings(u, 0.1, False), 0.25, 8, fps)
    if not rises:
        raise ValueError("没有检测到完整的起立动作：请让人物从坐姿起立站直，侧面全身入镜")
    rt = np.array([(b - a) / fps for a, b in rises])
    ft = np.array([(b - a) / fps for a, b in falls]) if falls else np.array([])

    peaks, delays = [], []
    for a, b in rises:
        i0, i1 = int(a), min(T - 1, int(b) + int(0.3 * fps))
        peaks.append(np.nanmax(lean[i0:i1 + 1]))
        w0 = max(0, int(a) - int(1.5 * fps))
        base = float(np.nanmedian(lean[w0:w0 + 5]))
        pk = float(np.nanmax(lean[w0:int(b) + 1]))
        if pk - base >= 8:
            idx = np.where(lean[w0:int(b) + 1] >= base + 0.1 * (pk - base))[0]
            if len(idx):
                delays.append((a - (w0 + idx[0])) / fps)
    cv = float(np.std(rt) / np.mean(rt) * 100) if len(rt) >= 3 else None

    warnings = []
    if not falls:
        warnings.append("没有检测到完整的坐下动作，坐下时间不输出。")
    if valid.sum() / T < 0.5:
        warnings.append("画面中能稳定识别人体的帧不足一半，结果仅供参考。")
    spread = float(np.nanmedian((np.abs(P(L.LEFT_SHOULDER)[:, 0] - P(L.RIGHT_SHOULDER)[:, 0]) / (torso + 1e-9))[valid]))
    if spread > 0.4:
        warnings.append("人物不像是正侧面（肩左右展开较大），躯干角度会有透视误差。")

    rise_med = float(np.median(rt))
    fall_med = float(np.median(ft)) if len(ft) else None
    flex = 90 + float(np.median(peaks))
    delay = float(np.median(delays)) if delays else None
    leg = lms[:, [N["hip"], N["knee"], N["ankle"]]]
    score_ok = (spread <= .4 and valid.mean() >= .85
                and _verified_cycle(rises, falls, u, h, leg, valid, fps, W, H))
    if not score_ok:
        warnings.append("未确认单次完整坐站，请侧面拍清髋膝踝，坐稳后站直停留，再坐稳。")
    values = dict(score_ok=bool(score_ok), rise_time=num(rise_med), fall_time=num(fall_med), trunk_flex=num(flex), pelvis_delay=num(delay),
                  reps=int(len(rises)), rise_cv=num(cv))
    M = [dict(group="坐到站", label="髋部上升次数", value=len(rises), unit="次", hint="髋高从 10% 升到 90% 计一次"),
         dict(group="坐到站", label="起身时间", value=num(rise_med), unit="s", hint="髋高 10%→90%，多次取中位数"),
         dict(group="坐到站", label="坐下时间", value=num(fall_med), unit="s", hint="髋高 90%→10%，多次取中位数"),
         dict(group="坐到站", label="起身时间变异系数", value=num(cv, 1), unit="%", hint="至少 3 次，耗时标准差除以均值，再乘 100%"),
         dict(group="坐到站", label="起身最大前倾", value=num(flex - 90, 1), unit="°", hint="直立为 0°，取起身中前倾峰值"),
         dict(group="坐到站", label="前倾与髋部上升时差", value=num(delay), unit="s", hint="躯干开始前倾 → 髋开始上升；躯干先动为正")]
    meta = dict(fps=num(fps), frames=T, valid_frames=int(valid.sum()), size=[W, H], near_side=near,
                rise_intervals_s=[[num(a / fps), num(b / fps)] for a, b in rises])
    S = dict(u=u, lean=lean, t=np.arange(T) / fps, rises=rises, falls=falls, fps=fps)
    hud = lambda i: [f"躯干前倾 {lean[i]:.0f}°   髋高 {u[i] * 100:.0f}%"]
    return dict(values=values, metrics=M, warnings=warnings, meta=meta, S=S, valid=valid, hud=hud)
