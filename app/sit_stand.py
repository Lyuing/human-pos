"""坐到站（侧面）。

定义（假定口径，待医院确认）：
  髋高 u：近侧髋的高度，按本视频坐姿=0、站姿=1 归一化。
  起身时间：u 从 10% 升到 90% 的时间；坐下时间：u 从 90% 降到 10% 的时间；多次取中位数。
  躯干前倾：起身过程中躯干前倾峰值，报告值 = 90° + 峰值（90° 为直立，与样例数值一致的约定）。
  骨盆延迟：躯干开始前倾 → 髋开始上升（u 过 10%）的时间差，躯干先动为正。
  站立骨盆 / 坐下骨盆：需要骨盆标记点，MediaPipe 只有髋关节点，不输出。
"""
import numpy as np

from common import (L, SIDES, crossings, num, pick_near, plt, require_detected, smooth)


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
    if len(rises) < 3:
        warnings.append(f"只检测到 {len(rises)} 次完整起立，时间指标不够稳；建议重复 3–5 次。")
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
    values = dict(rise_time=num(rise_med), fall_time=num(fall_med), trunk_flex=num(flex), pelvis_delay=num(delay),
                  reps=int(len(rises)), rise_cv=num(cv))
    M = [dict(group="坐到站", label="完整起立次数", value=len(rises), unit="次", hint="髋高从 10% 升到 90% 计一次"),
         dict(group="坐到站", label="起身时间", value=num(rise_med), unit="s", hint="髋高 10%→90%，多次取中位数"),
         dict(group="坐到站", label="坐下时间", value=num(fall_med), unit="s", hint="髋高 90%→10%，多次取中位数"),
         dict(group="坐到站", label="起身时间变异系数", value=num(cv, 1), unit="%", hint="至少 3 次才输出；越小越稳定"),
         dict(group="坐到站", label="起立时躯干前倾（报告口径）", value=num(flex, 1), unit="°", hint="90° + 起身中前倾峰值"),
         dict(group="坐到站", label="骨盆延迟", value=num(delay), unit="s", hint="躯干开始前倾 → 髋开始上升；躯干先动为正")]
    meta = dict(fps=num(fps), frames=T, valid_frames=int(valid.sum()), size=[W, H], near_side=near,
                rise_intervals_s=[[num(a / fps), num(b / fps)] for a, b in rises])
    S = dict(u=u, lean=lean, t=np.arange(T) / fps, rises=rises, falls=falls, fps=fps)
    hud = lambda i: [f"躯干前倾 {lean[i]:.0f}°   髋高 {u[i] * 100:.0f}%"]
    return dict(values=values, metrics=M, warnings=warnings, meta=meta, S=S, valid=valid, hud=hud)


def chart(S, out_png):
    t, fps = S["t"], S["fps"]
    fig, ax = plt.subplots(2, 1, figsize=(8, 5.6), sharex=True)
    ax[0].plot(t, S["u"] * 100, color="#0f7c78")
    for a, b in S["rises"]:
        ax[0].axvspan(a / fps, b / fps, color="#e8830c", alpha=0.25)
    for a, b in S["falls"]:
        ax[0].axvspan(a / fps, b / fps, color="#2f6fed", alpha=0.2)
    ax[0].set_title("髋高（0=坐，100=站；橙色=起身，蓝色=坐下）"); ax[0].set_ylabel("%")
    ax[1].plot(t, S["lean"], color="#6a4c93"); ax[1].axhline(0, color="gray", lw=0.8)
    ax[1].set_title("躯干前倾（正值为前倾）"); ax[1].set_ylabel("°"); ax[1].set_xlabel("时间 (s)")
    for a in ax:
        a.grid(alpha=0.25)
    plt.tight_layout(); plt.savefig(out_png, dpi=120); plt.close(fig)
